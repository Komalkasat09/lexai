"""Export the additional evidence as editable worksheets. No reviewer identity or hidden key."""
from pathlib import Path
import csv
import json
import sys
import textwrap
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from common import OUT, DATA

NAVY, TEAL, INK = "142E46", "02665F", "1B344B"
SAND, BLUE, PALE, WHITE = "FFEDCF", "E9F2FB", "E9F6F1", "FFFFFF"


def read(name):
    return json.loads((OUT / name).read_text())


def rows(name):
    with name.open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def table(book, name, title, note, columns, widths, values, flags=None):
    s = book.create_sheet(name)
    s.sheet_view.showGridLines = False
    s.sheet_view.zoomScale = 85
    s.sheet_properties.pageSetUpPr.fitToPage = True
    s.page_setup.orientation = "landscape"
    s.page_setup.fitToWidth, s.page_setup.fitToHeight = 1, 0
    s.print_title_rows = "1:4"
    s.freeze_panes = "B5"
    s.sheet_properties.tabColor = TEAL
    for j, width in enumerate(widths, 1):
        s.column_dimensions[get_column_letter(j)].width = width
    for r, value, size, fg, bg in [(1, title, 15, WHITE, NAVY), (2, note, 11, INK, BLUE)]:
        s.merge_cells(start_row=r, start_column=1, end_row=r, end_column=len(widths))
        c = s.cell(r, 1, value)
        c.font = Font(name="Calibri", bold=r==1, color=fg, size=size)
        c.fill = PatternFill("solid", fgColor=bg)
        c.alignment = Alignment(vertical="center", wrap_text=True, indent=1)
        s.row_dimensions[r].height = 36 if r == 1 else 48
    s.row_dimensions[3].height = 6
    for i, row in enumerate([columns] + values, 4):
        height = 0
        for j, (v, w) in enumerate(zip(row, widths, strict=True), 1):
            link = str(v).startswith("https://")
            c = s.cell(i, j, "Open source" if link else v)
            if link:
                c.hyperlink = v
            if c.data_type == "f":
                c.data_type = "s"
            height = max(height, len(textwrap.wrap(str(c.value), max(5, int(.86*w)-2))))
            c.font = Font(name="Calibri", size=10, bold=i==4 or j==1,
                          color=WHITE if i==4 else TEAL if link else INK,
                          underline="single" if link else None)
            bg = TEAL if i == 4 else SAND if flags and flags(row) else WHITE if i%2 else PALE
            c.fill = PatternFill("solid", fgColor=bg)
            c.alignment = Alignment(vertical="center", indent=1, wrap_text=True)
        s.row_dimensions[i].height = min(405, max(30, height * 16 + 8))
    s.auto_filter.ref = "A4:" + get_column_letter(len(columns)) + str(s.max_row)


def create(dst):
    w = Workbook()
    w.remove(w.active)
    w.properties.title = "ICICC 1997 | Citation translation evidence"
    w.properties.creator = "LexAI research"
    rep = read("replication.json")
    maps = rows(OUT / "mapping_audit.csv")
    mapping = [[r[k] for k in ("old","original_relation","original_targets","heading_targets","status","note",
                               "table_row_target","source")] for r in maps]
    for name, items in [("Exceptions",[r for r in mapping if r[4]!="match"]), ("All mappings",mapping)]:
        table(w,name,"01    /    NCRB correspondence    •    "+name,
              "Different means the printed targets differ. Absent means no explicit heading. T1 and T2 refer to the two HTML tables. R counts rows including headers. Target agreement does not establish legal equivalence.",
              ["Old section","Source type","Original targets","Printed targets","Status","Audit note","Table and row","NCRB"],[17,17,27,25,16,44,42,20],items,lambda r:r[4]!="match")
    caps = rows(OUT / "penalties.csv")
    table(w,"Penalties","02    /    Penalties in rewritten answers",
          "Selected Statute Drift answers only. Read the excerpt in context at the indicated line of the rewritten answer. The grade applies to the first citation. Amber marks numerical discrepancies.",
          ["Question ID","BNS clause","Unit","Stated","Statute","Check","Citation grade","Line","Excerpt from model output"],
          [26,16,14,12,12,15,17,11,86],
          [[r["qid"],r["bns"],r["unit"].upper(),int(r["stated"]),int(r["reference"]),
            "Match" if r["match"]=="True" else "Mismatch",r["first_citation_grade"],int(r["line"]),r["sentence"]]
           for r in caps], lambda r:r[5]=="Mismatch")
    table(w,"Statutory limits","03    /    Reference limits for the selected provisions",
          "Each row describes the branch used for the check. Blank cells fall outside this comparison. Confirm the clause and its exceptions in the full statutory text.",
          ["IPC","BNS","Months","INR","Scope","Source"], [14,16,16,16,65,20],
          [[r["ipc"],r["bns"],int(r["months"]) if r["months"] else None,int(r["inr"]) if r["inr"] else None,
            r["scope"],read("penalties.json")["source_url"]] for r in rows(DATA / "caps.csv")])
    table(w,"Citation detection","04    /    Citation detection by answer script",
          "Each distinct IPC section counts once per answer. Precision, recall and F1 are percentages. The independent benchmark parser supplies the reference.",
          ["Group","Answers","TP","FP","FN","Precision (%)","Recall (%)","F1 (%)"],[22,16,13,13,13,20,20,18],
          [[k.split(":")[-1].title()] + [v[f] for f in ("answers","tp","fp","fn","precision","recall","f1")]
           for k,v in rep["detection"].items()])
    dates = read("dates.json")
    table(w,"Date tests","05    /    Exact dates, ambiguous timelines and applicability",
          "The three tests use different criteria. The ambiguous timelines guided development. The savings cases are illustrative checks of the first act after translation.",
          ["Test","Group","Correct","Cases","Misses"],[32,36,18,18,18],
          [[label,k,c.get("exact",c.get("correct")),c["n"],c["n"]-c.get("exact",c.get("correct"))]
           for f,label in [("exact","Exact date"),("side","Timeline"),("lead_act","Savings provision")]
           for k,c in dates[f].items()],lambda r:r[4]>0)
    table(w,"Savings cases","06    /    Which act comes first?",
          "A note about the old code does not count if the leading act is wrong. Dates are parser outputs. A year alone may be represented by 1 June.",
          ["Provision","Scenario","Input","Parsed date","Expected","Observed","Rewritten text"],[24,54,20,17,17,17,59],
          [[r[k] for k in ("rule","question","original","parsed_date","expected_lead","lead","output")]
           for r in dates["examples"]],lambda r:r[4]!=r[5])
    table(w,"Retrieval","07    /    Retrieval and index comparison",
          "Hits count all 285 questions per period. Raw and translated scores are correct answers in the same 40 sampled offences. The later BNS-only and date-selected prompts coincide.",
          ["Method / index / period","Questions","Top 1","Top 3","Sample","Raw","Translated","Gains","Losses"],
          [39,17,13,13,13,13,17,12,12], [[k]+[v[f] for f in ("n","hit1","hit3","generated","before","after","gains","losses")]
          for k,v in read("retrieval.json")["groups"].items()])
    table(w,"Shared questions","08    /    Model comparison on 855 shared questions",
          "All values are counts. Raw and translated use the original lookup experiment. Audited uses printed targets only. Baseline rows have no retrieval.",
          ["System","N","Raw","Translated","Audited","Gains","Losses","Changed texts","Changed grades"],
          [39,10,10,16,13,12,12,18,18],[[k]+[v[f] for f in ("n","before","after","checked","gained","lost","changed_text","changed_correct")]
          for k,v in rep["same_855"].items()])
    w.save(dst)


if __name__ == "__main__":
    create(Path(sys.argv[1]))
