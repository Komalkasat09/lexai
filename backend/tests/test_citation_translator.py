"""Tests for rewriting old criminal-code citations into the law in force."""

import json
import os
import sys
from datetime import date

import pytest

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from llm.citation_translator import (  # noqa: E402
    CitationTranslator, find_citations, NEW_PATTERNS, OLD_PATTERNS, offence_date_from_text,
)


@pytest.fixture(scope="module")
def translator(tmp_path_factory):
    """A small table, so the tests do not depend on the full NCRB file."""
    table = {
        "old_to_new_act": {"IPC": "BNS", "CRPC": "BNSS", "IEA": "BSA"},
        "mapping": {
            "IPC:302": {"relation": "equivalent", "new": ["BNS:103"]},
            "IPC:299": {"relation": "equivalent", "new": ["BNS:100"]},
            "IPC:300": {"relation": "equivalent", "new": ["BNS:101"]},
            "IPC:420": {"relation": "merged", "new": ["BNS:318"]},
            "IPC:498A": {"relation": "split", "new": ["BNS:85", "BNS:86"]},
            "IPC:377": {"relation": "omitted", "new": []},
            "CRPC:438": {"relation": "equivalent", "new": ["BNSS:482"]},
            "IEA:65B": {"relation": "equivalent", "new": ["BSA:63"]},
        },
        "sections": {"BNS": [str(n) for n in range(1, 359)], "BNSS": [str(n) for n in range(1, 532)],
                     "BSA": [str(n) for n in range(1, 171)]},
    }
    path = tmp_path_factory.mktemp("table") / "table.json"
    path.write_text(json.dumps(table), encoding="utf-8")
    return CitationTranslator(path)


@pytest.mark.parametrize("text, expected", [
    ("Murder is punishable under Section 302 IPC.", "Murder is punishable under BNS Section 103 (formerly Section 302 IPC)."),
    ("Under Section 302 of the Indian Penal Code, 1860, murder", "Under BNS Section 103 (formerly Section 302 of the Indian Penal Code, 1860), murder"),
    ("covered by Section 498A IPC.", "covered by BNS Sections 85 and 86 (formerly Section 498A IPC)."),
    ("Sections 299 and 300 of the IPC define", "BNS Sections 100 and 101 (formerly Sections 299 and 300 of the IPC) define"),
    ("bail under Section 438 Cr.P.C.", "bail under BNSS Section 482 (formerly Section 438 Cr.P.C.)"),
    ("records: Section 65B of the Indian Evidence Act.", "records: BSA Section 63 (formerly Section 65B of the Indian Evidence Act)."),
    ("charged u/s 420 IPC", "charged BNS Section 318 (formerly u/s 420 IPC)"),
    ("**Section 302 IPC** prescribes death", "**BNS Section 103 (formerly Section 302 IPC)** prescribes death"),
    ("IPC 302(1) applies", "BNS Section 103 (formerly IPC 302(1)) applies"),
    ("charged under Section 498-A IPC", "charged under BNS Sections 85 and 86 (formerly Section 498-A IPC)"),
    ("Indian Penal Code, Section 498-A", "BNS Sections 85 and 86 (formerly Indian Penal Code, Section 498-A)"),
])
def test_rewrites_old_citations_in_place(translator, text, expected):
    assert translator.translate(text).text == expected


def test_hyphenated_suffix_is_one_section_not_its_number(translator):
    result = translator.translate("Section 498-A IPC")
    assert [c.sections for c in result.changes] == [["498A"]]


@pytest.mark.parametrize("text", ["IPC 302-and-something", "Section 302-like provisions of the IPC"])
def test_hyphen_followed_by_a_word_is_not_a_suffix(translator, text):
    result = translator.translate(text)
    assert all(c.sections == ["302"] for c in result.changes)


def test_omitted_section_is_annotated_not_mapped(translator):
    result = translator.translate("Section 377 IPC was read down.")
    assert result.text == "Section 377 IPC (IPC 377 omitted in the BNS, no successor provision) was read down."
    assert result.changes[0].relation == "omitted"


def test_list_mixing_omitted_and_live_sections(translator):
    result = translator.translate("Sections 377 and 302 IPC")
    assert result.text == "BNS Section 103 (formerly Sections 377 and 302 IPC; IPC 377 omitted in the BNS, no successor provision)"


def test_answer_that_already_gives_current_section_is_left_alone(translator):
    result = translator.translate("IPC 302 is now BNS 103.")
    assert result.text == "IPC 302 is now BNS 103."
    assert result.already_current == 1 and not result.changes


def test_split_counts_as_current_only_when_all_parts_given(translator):
    assert translator.translate("498A IPC, now BNS 85 and BNS 86").already_current == 1
    assert translator.translate("498A IPC, now BNS 85").changes


def test_unknown_old_section_is_reported_and_unchanged(translator):
    result = translator.translate("Section 999 IPC")
    assert result.text == "Section 999 IPC"
    assert result.unknown == ["IPC 999"]


def test_nonexistent_new_code_section_is_flagged(translator):
    result = translator.translate("Bail is under BNS 480 and BNSS 482; BSA 171 too.")
    assert result.nonexistent == ["BNS 480", "BSA 171"]
    assert result.text == "Bail is under BNS 480 and BNSS 482; BSA 171 too."


def test_years_and_act_names_alone_are_not_citations(translator):
    for text in ["The Indian Penal Code 1860 was replaced in 2024.", "The IPC is old.", "Code of Criminal Procedure, 1973"]:
        result = translator.translate(text)
        assert result.text == text and not result.changes


def test_offence_before_commencement_keeps_old_code(translator):
    result = translator.translate("Section 302 IPC applies.", offence_date=date(2022, 5, 1))
    assert result.text == "Section 302 IPC (governs offences before 1 July 2024; now BNS Section 103) applies."


def test_offence_after_commencement_translates(translator):
    result = translator.translate("Section 302 IPC applies.", offence_date=date(2025, 1, 1))
    assert result.text == "BNS Section 103 (formerly Section 302 IPC) applies."


@pytest.mark.parametrize("text, expected", [
    ('A case concerns an act committed in India on 9 March 2018. Under which Act?', date(2018, 3, 9)),
    ("This happened on March 9, 2018 in Delhi", date(2018, 3, 9)),
    ("The FIR was lodged on 2025-01-15.", date(2025, 1, 15)),
    ("Someone stole my phone. This happened in 2022 in India.", date(2022, 6, 1)),
    ("This happened in 2025 in India.", date(2025, 6, 1)),
    ("This happened in 2024.", None),
    ("What is the punishment for murder?", None),
    ("Explain Section 302 of the IPC, 1860", None),
])
def test_offence_date_from_text(text, expected):
    assert offence_date_from_text(text) == expected


def test_find_citations_prefers_longest_non_overlapping():
    cites = find_citations("Section 302 of the Indian Penal Code and 420 IPC", OLD_PATTERNS)
    assert [(act, secs) for _, _, act, secs in cites] == [("IPC", ["302"]), ("IPC", ["420"])]


def test_bns_is_not_read_inside_bnss():
    cites = find_citations("BNSS 482", NEW_PATTERNS)
    assert [(act, secs) for _, _, act, secs in cites] == [("BNSS", ["482"])]


def test_full_ncrb_table_known_entries():
    t = CitationTranslator()
    assert t.resolve("IPC", "302") == ("equivalent", ["BNS:103"])
    assert t.resolve("IPC", "498A") == ("split", ["BNS:85", "BNS:86"])
    assert t.resolve("IPC", "377")[0] == "omitted"
    assert t.resolve("CRPC", "436") == ("equivalent", ["BNSS:478"])
    assert t.section_exists("BNS", "358") and not t.section_exists("BNS", "359")
