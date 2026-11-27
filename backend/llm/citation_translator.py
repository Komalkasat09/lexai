"""Rewrites old Indian criminal-code citations in an answer into the law now in force.

A model may cite the Indian Penal Code, CrPC or Evidence Act from memory. This
module looks each such citation up in NCRB's official correspondence table and
rewrites it in place ("BNS Section 103 (formerly Section 302 IPC)"), notes
sections that have no successor, and flags citations to BNS/BNSS/BSA sections
that do not exist. Citations written in Hindi ("भारतीय दंड संहिता की धारा 302")
are read too, and rewritten in Hindi.
"""
import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

DEFAULT_TABLE = Path(__file__).resolve().parent.parent / "transition" / "ncrb_correspondence.json"
# Offences committed before this date are still governed by the old codes
# (BNS s.358, BNSS s.531, BSA s.170).
COMMENCEMENT = date(2024, 7, 1)

# Hindi names follow the English ones. The Indian Evidence Act and the Bharatiya
# Sakshya Adhiniyam share the Hindi name भारतीय साक्ष्य अधिनियम, so in Hindi each
# is recognised only with its year.
OLD_ACT_ALIASES: Dict[str, List[str]] = {
    "IPC": [r"Indian\s+Penal\s+Code(?:,?\s*(?:of\s+)?1860)?", r"Penal\s+Code", r"I\.\s?P\.\s?C\.?", r"IPC",
            r"भारतीय\s*द(?:ं|ण्)ड\s*संहिता(?:\s*,?\s*1860)?", r"आईपीसी", r"आई\.\s?पी\.\s?सी\.?",
            r"(?:ई|इ)ंडियन\s*पेनल\s*कोड(?:\s*,?\s*1860)?"],
    "CRPC": [r"Code\s+of\s+Criminal\s+Procedure(?:,?\s*(?:of\s+)?1973)?", r"Criminal\s+Procedure\s+Code",
             r"Cr\.\s?P\.\s?C\.?", r"CrPC",
             r"द(?:ं|ण्)ड\s*प्रक्रिया\s*संहिता(?:\s*,?\s*1973)?", r"सीआरपीसी", r"सी\.\s?आर\.\s?पी\.\s?सी\.?"],
    "IEA": [r"Indian\s+Evidence\s+Act(?:,?\s*(?:of\s+)?1872)?", r"Evidence\s+Act(?:,?\s*1872)?", r"IEA",
            r"भारतीय\s*साक्ष्य\s*अधिनियम\s*,?\s*1872"],
}
NEW_ACT_ALIASES: Dict[str, List[str]] = {
    "BNS": [r"Bharatiya\s+Nyaya\s+Sanhita(?:,?\s*2023)?", r"BNS",
            r"भारतीय\s*न्याय\s*संहिता(?:\s*,?\s*2023)?", r"बीएनएस", r"बी\.\s?एन\.\s?एस\.?"],
    "BNSS": [r"Bharatiya\s+Nagarik\s+Suraksha\s+Sanhita(?:,?\s*2023)?", r"BNSS",
             r"भारतीय\s*नागरिक\s*सुरक्षा\s*संहिता(?:\s*,?\s*2023)?", r"बीएनएसएस"],
    "BSA": [r"Bharatiya\s+Sakshya\s+Adhiniyam(?:,?\s*2023)?", r"BSA",
            r"भारतीय\s*साक्ष्य\s*अधिनियम\s*,?\s*2023", r"बीएसए"],
}
OLD_DISPLAY: Dict[str, str] = {"IPC": "IPC", "CRPC": "CrPC", "IEA": "Indian Evidence Act"}
HINDI_NAMES: Dict[str, str] = {"BNS": "भारतीय न्याय संहिता", "BNSS": "भारतीय नागरिक सुरक्षा संहिता",
                               "BSA": "भारतीय साक्ष्य अधिनियम, 2023", "IPC": "भारतीय दंड संहिता",
                               "CRPC": "दंड प्रक्रिया संहिता", "IEA": "भारतीय साक्ष्य अधिनियम, 1872"}
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
DEVANAGARI_LETTER = re.compile(r"[ऀ-॥॰-ॿ]")
# A section number with optional letters and sub-section brackets: 302, 498A, 2(1)(c).
# Letter suffixes may be hyphenated ("120-B", "498-A"), a common Indian style.
NUM = r"\d{1,3}(?!\d)(?:-?[A-Z]{1,2}(?![A-Za-z]))?(?:\s?\(\s?\d{1,2}\s?\))*(?:\s?\(\s?[a-z]{1,4}\s?\))*"
MARKER = r"(?:Sections?|Secs?\.?|Ss?\.|§§?|u/s\.?|under\s+section|धाराओं|धाराएँ|धाराएं|धारा|सेक्शन)"
# "की धारा", "के धारा", "में धारा": Hindi words between an Act's name and the section.
HINDI_OF = r"(?:(?:की|के|का|में)\s+)?"
# "Indian Penal Code (IPC), Section 302": an abbreviation or gloss in brackets after the name.
GLOSS = r"(?:\s*\([^()\n]{1,40}\))?"
NUM_LIST = rf"{NUM}(?:\s*(?:,|and|&|or|और|तथा|या)\s*{NUM})*"
# How far after a citation to look for the answer already giving the current section.
ALREADY_CURRENT_WINDOW = 80


MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], start=1)}


def offence_date_from_text(text: str) -> Optional[date]:
    """The date an offence happened, if the question states one; None otherwise.

    Reads ISO dates ("2018-03-09"), written dates ("9 March 2018", "March 9, 2018")
    and a bare year ("in 2022"), taking the first one found. A bare year becomes
    1 June of that year, except 2024, the year the new codes commenced, which is
    ambiguous and returns None.

    Args:
        text: The question.

    Returns:
        The offence date, or None when the question gives none or only 2024.
    """
    low = text.lower()
    candidates = []
    for m in re.finditer(r"\b(19\d\d|20\d\d)-(\d\d)-(\d\d)\b", low):
        candidates.append((m.start(), date(int(m.group(1)), int(m.group(2)), int(m.group(3)))))
    month = "|".join(MONTHS)
    for m in re.finditer(rf"\b(\d{{1,2}})\s+({month})\s*,?\s+(19\d\d|20\d\d)\b", low):
        candidates.append((m.start(), date(int(m.group(3)), MONTHS[m.group(2)], int(m.group(1)))))
    for m in re.finditer(rf"\b({month})\s+(\d{{1,2}}),?\s+(19\d\d|20\d\d)\b", low):
        candidates.append((m.start(), date(int(m.group(3)), MONTHS[m.group(1)], int(m.group(2)))))
    if candidates:
        return min(candidates)[1]
    year = re.search(r"\b(19[5-9]\d|20[0-4]\d)\b", low)
    if year and int(year.group(1)) != COMMENCEMENT.year:
        return date(int(year.group(1)), 6, 1)
    return None


@dataclass
class Change:
    """One rewritten old-code citation."""
    original: str
    act: str
    sections: List[str]
    relation: str
    replacement: str


@dataclass
class TranslationResult:
    """The rewritten text and what was done to it."""
    text: str
    changes: List[Change] = field(default_factory=list)
    already_current: int = 0
    unknown: List[str] = field(default_factory=list)
    nonexistent: List[str] = field(default_factory=list)


def _alias_group(aliases: List[str]) -> str:
    return "(?:" + "|".join(aliases) + ")"


def _base_section(token: str) -> str:
    """'302 (1)' -> '302', '498a' -> '498A', '120-B' -> '120B'."""
    return re.sub(r"\s|-|\(.*$", "", token).upper()


def _split_numbers(num_list: str) -> List[str]:
    return [_base_section(n) for n in re.findall(NUM, num_list)]


def _citation_patterns(aliases: Dict[str, List[str]]) -> List[Tuple[str, re.Pattern]]:
    """(act, compiled pattern) pairs; each pattern captures the number list as group 'nums'."""
    out = []
    for act, names in aliases.items():
        alias = _alias_group(names)
        boundary_l, boundary_r = r"(?<![A-Za-z])", r"(?![A-Za-z])"
        out += [
            (act, re.compile(rf"{boundary_l}{MARKER}\s*(?P<nums>{NUM_LIST})\s*,?\s*(?:of\s+)?(?:the\s+)?{alias}{boundary_r}")),
            # "<Indian Penal Code>, Section <302>": answers that fill a template's placeholders literally.
            (act, re.compile(rf"{boundary_l}(?:<{alias}>?|[\"“](?:[Tt]he\s+)?{alias}[\"”]|{alias}>?){GLOSS}\s*,?\s*{HINDI_OF}(?:{MARKER}\s*:?\s*)?<?"
                             rf"(?P<nums>{NUM_LIST})>?(?![\dA-Za-z])")),
            (act, re.compile(rf"(?<![\dA-Za-z(])(?P<nums>{NUM})\s+{alias}{boundary_r}")),
        ]
    return out


OLD_PATTERNS = _citation_patterns(OLD_ACT_ALIASES)
NEW_PATTERNS = _citation_patterns(NEW_ACT_ALIASES)


def find_citations(text: str, patterns) -> List[Tuple[int, int, str, List[str]]]:
    """Non-overlapping (start, end, act, sections) citations, leftmost and longest first.

    Args:
        text: Text to search.
        patterns: OLD_PATTERNS or NEW_PATTERNS.

    Returns:
        Citations sorted by position. Devanagari digits are read as digits; the
        positions refer to the text as given.
    """
    # Digit-for-digit replacement keeps every position the same as in the original.
    normalised = text.translate(DEVANAGARI_DIGITS)
    found = []
    for act, pattern in patterns:
        for m in pattern.finditer(normalised):
            found.append((m.start(), m.end(), act, _split_numbers(m.group("nums"))))
    found.sort(key=lambda c: (c[0], -(c[1] - c[0])))
    chosen, last_end = [], -1
    for citation in found:
        if citation[0] >= last_end:
            chosen.append(citation)
            last_end = citation[1]
    return chosen


class CitationTranslator:
    """Translates old-code citations using NCRB's official correspondence table."""

    def __init__(self, table_path: Path = DEFAULT_TABLE):
        """Load the correspondence table.

        Args:
            table_path: JSON written by scripts/build_correspondence_table.py.

        Raises:
            FileNotFoundError: if the table file does not exist.
            KeyError: if the file lacks the 'mapping', 'sections' or 'old_to_new_act' keys.
        """
        data = json.loads(Path(table_path).read_text(encoding="utf-8"))
        self.mapping: Dict[str, Dict] = data["mapping"]
        self.sections: Dict[str, set] = {act: set(nums) for act, nums in data["sections"].items()}
        self.new_act: Dict[str, str] = data["old_to_new_act"]

    def resolve(self, act: str, section: str) -> Tuple[str, List[str]]:
        """(relation, ["BNS:103", ...]) for one old section; ('unknown', []) if not in the table."""
        entry = self.mapping.get(f"{act}:{section}")
        if entry is None:
            return "unknown", []
        return entry["relation"], list(entry["new"])

    def section_exists(self, act: str, section: str) -> bool:
        """True when the section number is a real section of the act."""
        return section in self.sections.get(act, set())

    def _already_current(self, text: str, end: int, targets: List[str]) -> bool:
        window = text[end:end + ALREADY_CURRENT_WINDOW]
        cited = {f"{act}:{s}" for _, _, act, secs in find_citations(window, NEW_PATTERNS) for s in secs}
        return bool(targets) and set(targets) <= cited

    def _replacement(self, original: str, act: str, resolved: List[Tuple[str, str, List[str]]],
                     offence_date: Optional[date]) -> Tuple[str, str]:
        new_act = self.new_act[act]
        targets = [t for _, _, ts in resolved for t in ts]
        numbers = list(dict.fromkeys(t.split(":")[1] for t in targets))
        omitted = [s for s, rel, _ in resolved if rel == "omitted"]
        relation = "omitted" if omitted and not numbers else resolved[0][1]
        if DEVANAGARI_LETTER.search(original):
            return self._hindi_replacement(original, act, new_act, numbers, omitted, offence_date), relation
        new_text = (f"{new_act} Section{'s' if len(numbers) > 1 else ''} "
                    + (" and ".join(numbers) if len(numbers) <= 2 else ", ".join(numbers[:-1]) + " and " + numbers[-1])
                    ) if numbers else ""
        omitted_note = (f"{act if act != 'CRPC' else 'CrPC'} {', '.join(omitted)} omitted in the {new_act}, "
                        "no successor provision") if omitted else ""
        pre_commencement = offence_date is not None and offence_date < COMMENCEMENT
        # Substantive liability for an earlier offence stays under the IPC (BNS s.358); procedure and
        # evidence follow the new codes except for proceedings already pending (BNSS s.531(2)).
        if pre_commencement and act == "IPC":
            note = "; ".join(x for x in [f"governs offences before 1 July 2024; now {new_text}" if new_text else "",
                                         omitted_note] if x)
            return f"{original} ({note})", relation
        pending = f"; proceedings pending on 1 July 2024 continue under the {OLD_DISPLAY[act]}" if pre_commencement else ""
        if not numbers:
            return f"{original} ({omitted_note}{pending})", relation
        tail = f"; {omitted_note}" if omitted_note else ""
        return f"{new_text} (formerly {original}{tail}{pending})", relation

    @staticmethod
    def _hindi_replacement(original: str, act: str, new_act: str, numbers: List[str], omitted: List[str],
                           offence_date: Optional[date]) -> str:
        """The Hindi rewrite of one citation that was written in Hindi.

        Args:
            original: The citation as written ("भारतीय दंड संहिता की धारा 302").
            act: Its old act (IPC, CRPC or IEA).
            new_act: The act that replaced it (BNS, BNSS or BSA).
            numbers: Successor section numbers, in order.
            omitted: Cited sections the new act dropped.
            offence_date: The offence date, or None for the law in force today.

        Returns:
            "भारतीय न्याय संहिता की धारा 103 (पूर्व में भारतीय दंड संहिता की धारा 302)",
            or the original with a Hindi note when the old law still governs or
            no successor exists.
        """
        joined = " और ".join(numbers) if len(numbers) <= 2 else ", ".join(numbers[:-1]) + " और " + numbers[-1]
        new_text = f"{HINDI_NAMES[new_act]} की {'धाराएँ' if len(numbers) > 1 else 'धारा'} {joined}" if numbers else ""
        omitted_note = (f"{HINDI_NAMES[act]} की धारा {', '.join(omitted)} {HINDI_NAMES[new_act]} में हटा दी गई है, "
                        "इसका कोई उत्तराधिकारी प्रावधान नहीं है") if omitted else ""
        pre_commencement = offence_date is not None and offence_date < COMMENCEMENT
        if pre_commencement and act == "IPC":
            note = "; ".join(x for x in [f"1 जुलाई 2024 से पहले के अपराधों पर लागू; अब {new_text}" if new_text else "",
                                         omitted_note] if x)
            return f"{original} ({note})"
        pending = f"; 1 जुलाई 2024 को लंबित कार्यवाहियाँ {HINDI_NAMES[act]} के अधीन जारी रहेंगी" if pre_commencement else ""
        if not numbers:
            return f"{original} ({omitted_note}{pending})"
        tail = f"; {omitted_note}" if omitted_note else ""
        return f"{new_text} (पूर्व में {original}{tail}{pending})"

    def translate(self, text: str, offence_date: Optional[date] = None) -> TranslationResult:
        """Rewrite every old-code citation in text and check new-code citations exist.

        Args:
            text: An answer.
            offence_date: When the offence was committed, if the question says. None
                means the law in force today (the BNS, BNSS and BSA).

        Returns:
            TranslationResult with the rewritten text, each change, citations left
            alone because the answer already gives the current section, old
            sections missing from the table, and nonexistent new-code citations
            (checked on the original text).
        """
        result = TranslationResult(text=text)
        for _, _, act, secs in find_citations(text, NEW_PATTERNS):
            result.nonexistent += [f"{act} {s}" for s in secs if not self.section_exists(act, s)]

        pieces, cursor = [], 0
        for start, end, act, secs in find_citations(text, OLD_PATTERNS):
            resolved = []
            for s in secs:
                relation, targets = self.resolve(act, s)
                if relation == "unknown":
                    result.unknown.append(f"{act} {s}")
                else:
                    resolved.append((s, relation, targets))
            if not resolved:
                continue
            targets = [t for _, _, ts in resolved for t in ts]
            if offence_date is None and self._already_current(text, end, targets):
                result.already_current += 1
                continue
            original = text[start:end]
            replacement, relation = self._replacement(original, act, resolved, offence_date)
            pieces.append(text[cursor:start])
            pieces.append(replacement)
            cursor = end
            result.changes.append(Change(original, act, [s for s, _, _ in resolved], relation, replacement))
        pieces.append(text[cursor:])
        result.text = "".join(pieces)
        return result
