"""Tests for the flag-only version on the lawyer review sheet: each stale citation is
marked once, a citation inside a longer one is not marked twice, and nothing else changes."""

import os
import sys

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(BACKEND)
sys.path.append(os.path.join(BACKEND, "scripts"))

from build_lawyer_review import FLAG_MARK, flag_only  # noqa: E402


def test_marks_every_occurrence_once():
    answer = "Charge under IPC 302. IPC 302 carries death or life imprisonment."
    assert flag_only(answer, ["IPC 302"]) == (
        f"Charge under IPC 302{FLAG_MARK}. IPC 302{FLAG_MARK} carries death or life imprisonment.")


def test_nested_citation_is_not_marked_twice():
    answer = "See Section 302 of the IPC, and Section 302 alone."
    out = flag_only(answer, ["Section 302", "Section 302 of the IPC"])
    assert out == f"See Section 302 of the IPC{FLAG_MARK}, and Section 302{FLAG_MARK} alone."
    assert out.count(FLAG_MARK) == 2


def test_special_characters_are_literal():
    answer = "Under u/s. 498-A (IPC) the husband may be charged."
    assert flag_only(answer, ["u/s. 498-A (IPC)"]) == f"Under u/s. 498-A (IPC){FLAG_MARK} the husband may be charged."


def test_no_citations_leaves_answer_unchanged():
    assert flag_only("BNS Section 103 applies.", []) == "BNS Section 103 applies."
