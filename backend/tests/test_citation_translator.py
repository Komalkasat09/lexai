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


def test_procedure_before_commencement_follows_new_code_with_pending_note(translator):
    result = translator.translate("Apply under Section 438 CrPC.", offence_date=date(2022, 5, 1))
    assert result.text == ("Apply under BNSS Section 482 (formerly Section 438 CrPC; "
                           "proceedings pending on 1 July 2024 continue under the CrPC).")


def test_evidence_before_commencement_follows_new_code_with_pending_note(translator):
    result = translator.translate("Section 65B IEA governs it.", offence_date=date(2022, 5, 1))
    assert result.text == ("BSA Section 63 (formerly Section 65B IEA; "
                           "proceedings pending on 1 July 2024 continue under the Indian Evidence Act) governs it.")


def test_mixed_codes_before_commencement(translator):
    result = translator.translate("Section 302 IPC; bail under Section 438 CrPC.", offence_date=date(2022, 5, 1))
    assert result.text == ("Section 302 IPC (governs offences before 1 July 2024; now BNS Section 103); bail under "
                           "BNSS Section 482 (formerly Section 438 CrPC; proceedings pending on 1 July 2024 continue "
                           "under the CrPC).")


def test_procedure_today_has_no_pending_note(translator):
    assert translator.translate("Section 438 CrPC").text == "BNSS Section 482 (formerly Section 438 CrPC)"


def test_hindi_procedure_before_commencement(translator):
    out = translator.translate("दंड प्रक्रिया संहिता की धारा 438", offence_date=date(2022, 6, 1)).text
    assert out == ("भारतीय नागरिक सुरक्षा संहिता की धारा 482 (पूर्व में दंड प्रक्रिया संहिता की धारा 438; "
                   "1 जुलाई 2024 को लंबित कार्यवाहियाँ दंड प्रक्रिया संहिता के अधीन जारी रहेंगी)")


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
    ("What does Section 103 of the Bharatiya Nyaya Sanhita, 2023 punish?", None),
    ("What is an offence under section 82 of Act 2 of 1974?", None),
    ("Under the BNS, 2023, what covers a robbery that happened in 2025?", date(2025, 6, 1)),
    ("He was charged under the IPC in 2022.", date(2022, 6, 1)),
    ("The assault took place on 28.06.2024.", date(2024, 6, 28)),
    ("The theft happened on 5th July 2024.", date(2024, 7, 5)),
    ("The theft happened on 2 Sept 2024.", date(2024, 9, 2)),
    ("He was attacked in June 2024.", date(2024, 6, 1)),
    ("चोरी 28 जून 2024 को हुई।", date(2024, 6, 28)),
    ("चोरी २८ जून २०२४ को हुई।", date(2024, 6, 28)),
    ("It happened on 31/02/2023.", None),
    ("An FIR was registered on 12 August 2024 for a murder committed on 10 May 2023.", date(2023, 5, 10)),
    ("The cruelty went on from January 2023 to November 2024.", None),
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


@pytest.mark.parametrize("text, expected", [
    ("भारतीय दंड संहिता, 1860 की धारा 302 के तहत", "भारतीय न्याय संहिता की धारा 103 (पूर्व में भारतीय दंड संहिता, 1860 की धारा 302) के तहत"),
    ("आई.पी.सी., धारा 302 लागू", "भारतीय न्याय संहिता की धारा 103 (पूर्व में आई.पी.सी., धारा 302) लागू"),
    ("आईपीसी की धारा ३०२", "भारतीय न्याय संहिता की धारा 103 (पूर्व में आईपीसी की धारा ३०२)"),
    ("धारा 302 आईपीसी के अंतर्गत", "भारतीय न्याय संहिता की धारा 103 (पूर्व में धारा 302 आईपीसी) के अंतर्गत"),
    ("भारतीय दंड संहिता में धारा 420", "भारतीय न्याय संहिता की धारा 318 (पूर्व में भारतीय दंड संहिता में धारा 420)"),
    ("IPC, धारा 302 और 420", "भारतीय न्याय संहिता की धाराएँ 103 और 318 (पूर्व में IPC, धारा 302 और 420)"),
    ("दंड प्रक्रिया संहिता की धारा 438", "भारतीय नागरिक सुरक्षा संहिता की धारा 482 (पूर्व में दंड प्रक्रिया संहिता की धारा 438)"),
    ("भारतीय साक्ष्य अधिनियम, 1872 की धारा 65B", "भारतीय साक्ष्य अधिनियम, 2023 की धारा 63 (पूर्व में भारतीय साक्ष्य अधिनियम, 1872 की धारा 65B)"),
])
def test_hindi_citation_is_rewritten_in_hindi(translator, text, expected):
    assert translator.translate(text).text == expected


def test_hindi_evidence_act_without_year_is_ambiguous_and_left_alone(translator):
    # भारतीय साक्ष्य अधिनियम names both the Indian Evidence Act and the Bharatiya Sakshya Adhiniyam.
    text = "भारतीय साक्ष्य अधिनियम की धारा 65B"
    result = translator.translate(text)
    assert result.text == text and not result.changes


def test_hindi_new_code_citation_is_left_alone(translator):
    for text in ("BNS धारा 103 लागू होती है।", "भारतीय न्याय संहिता की धारा 103"):
        result = translator.translate(text)
        assert result.text == text and not result.changes


def test_hindi_omitted_and_pre_commencement_notes_are_hindi(translator):
    omitted = translator.translate("भारतीय दंड संहिता की धारा 377").text
    assert omitted == ("भारतीय दंड संहिता की धारा 377 (भारतीय दंड संहिता की धारा 377 भारतीय न्याय संहिता में हटा दी गई है, "
                       "इसका कोई उत्तराधिकारी प्रावधान नहीं है)")
    old = translator.translate("आईपीसी की धारा 302", offence_date=date(2022, 6, 1)).text
    assert old == "आईपीसी की धारा 302 (1 जुलाई 2024 से पहले के अपराधों पर लागू; अब भारतीय न्याय संहिता की धारा 103)"


def test_devanagari_digits_are_read_as_section_numbers():
    assert find_citations("धारा ४९८A आईपीसी", OLD_PATTERNS)[0][2:] == ("IPC", ["498A"])


@pytest.mark.parametrize("text, expected", [
    ("<Indian Penal Code>, Section <302>", "BNS Section 103 (formerly <Indian Penal Code>, Section <302>)"),
    ("<IPC>, Section 420", "BNS Section 318 (formerly <IPC>, Section 420)"),
    ('Under "The Indian Penal Code, 1860", Section 302.', 'Under BNS Section 103 (formerly "The Indian Penal Code, 1860", Section 302).'),
    ("Indian Penal Code (IPC), Section 302", "BNS Section 103 (formerly Indian Penal Code (IPC), Section 302)"),
    ("Indian Penal Code (IPC)  धारा: 302", "भारतीय न्याय संहिता की धारा 103 (पूर्व में Indian Penal Code (IPC)  धारा: 302)"),
])
def test_placeholder_quote_and_gloss_forms(translator, text, expected):
    assert translator.translate(text).text == expected


@pytest.mark.parametrize("text", [
    'He said "IPC 302 applies"',
    "The Indian Penal Code (1860) was replaced; the accused was 42 years old.",
])
def test_quotes_stay_balanced_and_bracketed_years_are_not_sections(translator, text):
    out = translator.translate(text).text
    assert out.count('"') == text.count('"')
    assert "42" not in "".join(c.original for c in translator.translate(text).changes)
