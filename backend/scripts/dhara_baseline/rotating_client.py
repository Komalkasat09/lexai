"""Lets Dhara's model calls use several Groq keys in turn, at temperature 0.

Groq limits tokens per organisation per day. Dhara reads one key and, after four failed tries,
quietly returns an empty answer. This stands in for its client: on a rate-limit error it moves to
the next key, and only when every key has just failed does it wait and start again, so a question
is never answered "empty" because of quota. Key values are never printed.
"""

import logging
import re
import time
from pathlib import Path
from typing import Any, List

from openai import OpenAI, RateLimitError

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
KEY_LINE = re.compile(r"^\s*(GROQ_API_KEY(?:_\d+)?)\s*=\s*['\"]?([^'\"\s#]+)")
log = logging.getLogger("rotating_client")


def read_keys(env_file: Path) -> List[str]:
    """Read GROQ_API_KEY and GROQ_API_KEY_<n> values from a .env file, in numeric order.

    @param env_file: the .env file holding the keys.
    @returns: distinct key values, primary first.
    @throws FileNotFoundError: if the file does not exist.
    @throws ValueError: if it holds no Groq key.
    """
    found = []
    for line in env_file.read_text(encoding="utf-8").splitlines():
        m = KEY_LINE.match(line)
        if m:
            suffix = m.group(1).rsplit("_", 1)[-1]
            found.append((int(suffix) if suffix.isdigit() else 0, m.group(2)))
    keys = list(dict.fromkeys(value for _, value in sorted(found)))
    if not keys:
        raise ValueError(f"no GROQ_API_KEY entries in {env_file}")
    return keys


class _Completions:
    """The chat.completions part of the client: create() with rotation."""

    def __init__(self, owner: "RotatingClient") -> None:
        self.owner = owner

    def create(self, **request: Any) -> Any:
        """Send one chat completion, moving to the next key on rate limits.

        @param request: the arguments Dhara passes to chat.completions.create.
        @returns: the completion from the first key that is not rate-limited.
        @throws Exception: any error other than a rate limit, unchanged.
        """
        request.setdefault("temperature", 0)
        return self.owner.call(request)


class _Chat:
    def __init__(self, owner: "RotatingClient") -> None:
        self.completions = _Completions(owner)


class RotatingClient:
    """A stand-in for openai.OpenAI that rotates through Groq keys."""

    def __init__(self, keys: List[str], wait_all_s: float = 600.0) -> None:
        """Keep one client per key.

        @param keys: Groq API keys.
        @param wait_all_s: how long to wait when every key has just hit its limit.
        @returns: None.
        @throws ValueError: if no keys are given.
        """
        if not keys:
            raise ValueError("no keys")
        self.clients = [OpenAI(api_key=k, base_url=GROQ_BASE_URL, max_retries=0) for k in keys]
        self.current = 0
        self.wait_all_s = wait_all_s
        self.chat = _Chat(self)

    def call(self, request: dict) -> Any:
        """Try each key from the current one; wait and retry when all are rate-limited.

        @param request: the completion arguments.
        @returns: the completion.
        @throws Exception: any non-rate-limit error.
        """
        while True:
            for _ in range(len(self.clients)):
                try:
                    return self.clients[self.current].chat.completions.create(**request)
                except RateLimitError as err:
                    per_minute = "per minute" in str(err).lower()
                    log.warning("key %d rate-limited (%s); moving on", self.current + 1,
                                "per minute" if per_minute else "per day")
                    self.current = (self.current + 1) % len(self.clients)
            log.warning("all %d keys rate-limited; waiting %.0f s", len(self.clients), self.wait_all_s)
            time.sleep(self.wait_all_s)
