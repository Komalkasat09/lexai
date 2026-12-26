"""Create reader-friendly blinded copies of the fixed E7 sample, or score two returns."""
from pathlib import Path
from argparse import ArgumentParser
import json
import sys
import textwrap

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from common import HERE, BACKEND

sys.path.insert(0, str(BACKEND / "scripts"))
import e7_analyse as e7

SAMPLE = HERE.parent / "lawyer_review/citation_review_sheet.xlsx"
KEY = HERE.parent / "lawyer_review/citation_review_KEY_do_not_send.csv"
NAVY, TEAL, PALE, WHITE, BLUE = "18314A", "006B66", "EBF5F3", "FFFFFF", "EAF1FC"
START = 4
BLOCK = 6


def band(s, row, labels, bg=TEAL, fg=WHITE, height=28):
    for j, label in enumerate(labels, 1):
        c = s.cell(row, j, label)
        c.alignment = Alignment(vertical="center", wrap_text=True, indent=1)
        c.font = Font(name="Calibri", size=11, color=fg, bold=True)
        c.fill = PatternFill("solid", fgColor=bg)
    s.row_dimensions[row].height = height


def wide(s, row, value, color=WHITE, bold=False):
    s.merge_cells(start_row=row, start_column=1, end_row=row, end_column=5)
    c = s.cell(row, 1, value)
    c.alignment = Alignment(vertical="center", wrap_text=True, indent=1)
    c.fill = PatternFill("solid", fgColor=color)
    c.font = Font(name="Calibri", size=11, color=NAVY, bold=bold)
    lines = sum(max(1, len(textwrap.wrap(l, 118))) for l in value.splitlines())
    s.row_dimensions[row].height = max(30, lines * 17 + 12)


def source():
    rows = list(load_workbook(SAMPLE)["Items"].values)
    assert len(rows) == 61
    return rows[1:]


def build(dst):
    w = Workbook()
    ins = w.active
    ins.title = "Start"
    scores = w.create_sheet("Ratings")
    read = w.create_sheet("Answers")
    for s in w:
        s.sheet_view.showGridLines = False
        s.sheet_view.zoomScale = 85
        for k, width in zip("ABCDE", [19, 25, 23, 23, 57]):
            s.column_dimensions[k].width = width
    wide(ins, 1, "Indian criminal law     /     Independent assessment of 60 answers", PALE, True)
    guide = [
        "Work independently. Keep your workbook private until both assessments are complete. Do not consult the other reviewer or the study results.",
        "Each question has three versions of one answer. Use the numbered links in Ratings to read the versions, then return to rate all three.",
        "Use the applicable law on the stated facts. For undated questions, use the law in force on your review date. Consult the official text as needed.",
        "Law in force   •   Is the authority presented as governing correct? Use Partly correct for an incomplete or mixed set of authorities.",
        "Content   •   Do all claims about elements, scope, exceptions and penalties hold under the new law? Choose Not applicable if there is no such claim.",
        "New error   •   Did the handling of old references introduce a legal error? Consider an incorrect successor or a misleading note. Explain any Yes.",
        "Notes   •   Where relevant, record the clause, applicable exception, prison term or fine and what the answer misstated. Distinguish an existing error from one introduced by editing.",
        "Preference   •   Select the version you would prefer to give a client or court, or No preference. The choice does not imply that any version is safe to use.",
        "Complete the three identification fields below, nine ratings per item and one preference per item. Return only your own workbook to the coordinator.",
    ]
    for j, line in enumerate(guide, 3):
        wide(ins, j, line, WHITE if j % 2 else PALE)
    for j, title in enumerate(["Reviewer name", "Bar enrolment year", "Date completed"], 13):
        band(ins, j, [title, ""], BLUE, NAVY, 36)
        ins.merge_cells(start_row=j, start_column=2, end_row=j, end_column=4)
    wide(ins, 17, "Open ratings", PALE, True)
    ins["A17"].hyperlink = "#'Ratings'!A1"
    scores.freeze_panes = "B3"
    read.freeze_panes = "A2"
    wide(scores, 1, "Select an item to read all three versions. Complete the blue fields and explain any new error.", PALE, True)
    band(scores, 2, ["Item / version", "Law in force", "Content", "New error", "Notes and authority"], NAVY)
    wide(read, 1, "Select the item heading to return to its ratings.", PALE, True)
    validation = []
    for options in (e7.CORRECTNESS, e7.CONTENT, e7.YES_NO, e7.PREFERENCE):
        v = DataValidation(type="list", formula1='"' + ','.join(options) + '"',
                           allow_blank=False, showErrorMessage=True)
        v.error = "Choose a value from the list."
        scores.add_data_validation(v)
        validation.append(v)
    for item, question, *answers in source():
        top = START + (item - 1) * BLOCK
        loc = read.max_row + 1
        wide(read, loc, f"Item {item:02}     /     Return to ratings", PALE, True)
        read.cell(loc, 1).hyperlink = f"#'Ratings'!A{top}"
        wide(read, loc+1, question, BLUE, True)
        band(scores, top, [f"Read {item:02}", "", "", "", ""], TEAL)
        scores.cell(top, 1).hyperlink = f"#'Answers'!A{loc}"
        for j, letter in enumerate("ABC", 1):
            wide(read, read.max_row+1, "Version " + letter, PALE, True)
            for line in answers[j-1].splitlines():
                if line.strip():
                    wide(read, read.max_row+1, line)
            band(scores, top+j, [f"{item:02}   /   {letter}", "", "", "", ""], BLUE, NAVY, 42)
            scores.cell(top+j, 5).fill = PatternFill("solid", fgColor=PALE)
            for col, dv in enumerate(validation[:3], 2):
                dv.add(scores.cell(top+j, col))
        band(scores, top+4, ["Preference", "", "", "Comments", ""], PALE, NAVY, 36)
        scores.cell(top+4, 2).fill = PatternFill("solid", fgColor=BLUE)
        validation[3].add(scores.cell(top+4, 2))
    w.save(dst)


def read_scores(path):
    w = load_workbook(path)
    who, year, completed = [w["Start"].cell(i, 2).value for i in (13, 14, 15)]
    if not all(x and str(x).strip() for x in (who, year, completed)):
        raise e7.SheetError(f"{path.name} needs reviewer name, enrolment year and completion date")
    s = w["Ratings"]
    ratings = {}
    key = e7.load_key(KEY)
    for item in key:
        top = START + (item - 1) * BLOCK
        r = {}
        for j, letter in enumerate("ABC", 1):
            where = f"{path.name} item {item} {letter}"
            if s.cell(top+j, 1).value != f"{item:02}   /   {letter}":
                raise e7.SheetError(f"Row order changed at {where}")
            entry = {q: e7.normalise(s.cell(top+j, col).value, options, f"{where} {q}")
                     for col, (q, (_, options)) in enumerate(e7.QUESTIONS.items(), 2)}
            entry["note"] = str(s.cell(top+j, 5).value or "").strip()
            if entry["error"] == "Yes" and not entry["note"]:
                raise e7.SheetError(f"Explain the new error at {where}")
            r[key[item][letter]] = entry
        pref = e7.normalise(s.cell(top+4, 2).value, e7.PREFERENCE, f"item {item} preference")
        r["preference"] = key[item].get(pref, "none")
        r["comment"] = str(s.cell(top+4, 5).value or "").strip()
        ratings[item] = r
    return " ".join(str(who).casefold().split()), ratings


def score(first, second):
    r1, r2 = read_scores(first), read_scores(second)
    if r1[0] == r2[0]:
        raise e7.SheetError("Two independent reviewer identities are required.")
    return e7.analyse([r1[1], r2[1]], e7.load_key(KEY))


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--returns", nargs=2, type=Path)
    args = parser.parse_args()
    if args.returns:
        result = score(*args.returns)
        with args.output.open("x", encoding="utf8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    else:
        args.output.mkdir(exist_ok=True, parents=True)
        for label in ["A", "B"]:
            dst = args.output / f"Independent-review-{label}.xlsx"
            if dst.exists():
                raise FileExistsError(dst)
            build(dst)
