"""Writes the results workbook."""
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

HEADERS = [("Test ID", 9), ("Module", 12), ("Priority", 9), ("Test case", 30), ("Preconditions", 24),
           ("Steps", 44), ("Expected result", 36), ("Actual result", 52), ("Status", 11),
           ("Judge / notes", 30), ("Run mode", 16), ("Executed at", 18), ("Screenshot", 22)]
KEYS = ["id", "module", "priority", "title", "pre", "steps", "expected", "actual", "status",
        "notes", "mode", "when", "shot"]
THIN = Side(style="thin", color="BFBFBF")


def put(ws, row, col, value):
    cell = ws.cell(row, col, value)
    if isinstance(value, str):
        cell.data_type = "s"  # page text must never become an Excel formula
    cell.font = Font(name="Arial", size=10)
    cell.alignment = Alignment(wrap_text=True, vertical="top")
    cell.border = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
    return cell


def header(ws, titles):
    for col, (title, width) in enumerate(titles, 1):
        cell = put(ws, 1, col, title)
        cell.font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="23303F")
        ws.column_dimensions[cell.column_letter].width = width


def write_report(path, results, summary_text):
    wb = Workbook()
    ws = wb.active
    ws.title = "Test Cases"
    header(ws, HEADERS)
    for row, result in enumerate(results, 2):
        for col, key in enumerate(KEYS, 1):
            put(ws, row, col, result[key])
        if result["shot"]:
            ws.cell(row, len(KEYS)).hyperlink = result["shot"]
    last = len(results) + 1
    ws.freeze_panes = "E2"
    ws.auto_filter.ref = f"A1:M{last}"
    for word, colour in (("PASS", "C6EFCE"), ("FAIL", "FFC7CE"), ("BLOCKED", "FFEB9C")):
        ws.conditional_formatting.add(f"I2:I{last}", CellIsRule(
            operator="equal", formula=[f'"{word}"'], fill=PatternFill("solid", bgColor=colour)))

    s = wb.create_sheet("Summary", 0)
    header(s, [("Measure", 22), ("Value", 70)])
    status = f"'Test Cases'!$I$2:$I${last}"
    rows = [("Total test cases", f"=COUNTA({status})"), ("Passed", f'=COUNTIF({status},"PASS")'),
            ("Failed", f'=COUNTIF({status},"FAIL")'), ("Blocked", f'=COUNTIF({status},"BLOCKED")'),
            ("Pass rate (of executed)", "=IFERROR(B3/(B3+B4),0)")]
    for row, (label, formula) in enumerate(rows, 2):
        put(s, row, 1, label)
        put(s, row, 2, formula).data_type = "f"
        s.cell(row, 2).alignment = Alignment(horizontal="left")
    s["B6"].number_format = "0.0%"
    put(s, 7, 1, "Run notes")
    put(s, 7, 2, summary_text)
    for sheet in wb:
        sheet.page_setup.orientation = "landscape"
        sheet.page_setup.fitToHeight = 0
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
    wb.save(path)
