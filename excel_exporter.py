"""
excel_exporter.py
------------------
Builds a fully styled, formula-driven Excel workbook (.xlsx) summarizing
student evaluations using openpyxl. Nothing here touches Flask directly —
`build_evaluation_report()` takes plain data and returns an in-memory
BytesIO buffer, so it can be unit-tested or reused outside the web app.

Sheet layout
------------
Row 1        : Title banner (merged, deep navy background)
Row 2        : Subtitle / generated timestamp (merged)
Row 3        : blank spacer
Row 4        : column headers
Row 5..N     : one row per evaluation, with a native Excel formula for
               the row average (=AVERAGE(D:F)) rather than a hard-coded
               number, so the sheet stays "live" if a grader tweaks scores.
Row N+2      : Class Summary row using =AVERAGE(...) / =COUNTA(...)
Chart        : embedded BarChart comparing average tech_skills,
               problem_solving, and communication across the class.
"""

from io import BytesIO
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.formatting.rule import CellIsRule
from openpyxl.chart import BarChart, Reference
from openpyxl.utils import get_column_letter

# --- Theme constants ---------------------------------------------------
NAVY = "1F4E79"
NAVY_LIGHT = "2E6DA4"
WHITE = "FFFFFF"
ZEBRA_FILL = "F2F6FA"
GREEN_FILL = "C6EFCE"
GREEN_FONT = "006100"
RED_FILL = "FFC7CE"
RED_FONT = "9C0006"
BORDER_COLOR = "B7C6D6"

HEADER_ROW = 4
DATA_START_ROW = 5

THIN_BORDER = Border(
    left=Side(style="thin", color=BORDER_COLOR),
    right=Side(style="thin", color=BORDER_COLOR),
    top=Side(style="thin", color=BORDER_COLOR),
    bottom=Side(style="thin", color=BORDER_COLOR),
)

COLUMNS = [
    ("Student", 28),
    ("Session Date", 14),
    ("Tech Skills", 14),
    ("Problem Solving", 16),
    ("Communication", 16),
    ("Average Score", 15),
    ("Evaluator", 18),
    ("Comments", 35),
]


def _style_title_banner(ws, last_col_letter):
    ws.merge_cells(f"A1:{last_col_letter}1")
    ws.merge_cells(f"A2:{last_col_letter}2")

    title_cell = ws["A1"]
    title_cell.value = "TechLab — Student Performance Evaluation Report"
    title_cell.font = Font(name="Calibri", size=16, bold=True, color=WHITE)
    title_cell.fill = PatternFill("solid", fgColor=NAVY)
    title_cell.alignment = Alignment(horizontal="center", vertical="center")

    subtitle_cell = ws["A2"]
    subtitle_cell.value = f"Generated {datetime.now().strftime('%B %d, %Y at %I:%M %p')}"
    subtitle_cell.font = Font(name="Calibri", size=10, italic=True, color=WHITE)
    subtitle_cell.fill = PatternFill("solid", fgColor=NAVY_LIGHT)
    subtitle_cell.alignment = Alignment(horizontal="center", vertical="center")

    ws.row_dimensions[1].height = 28
    ws.row_dimensions[2].height = 18


def _style_headers(ws):
    for col_idx, (label, _width) in enumerate(COLUMNS, start=1):
        cell = ws.cell(row=HEADER_ROW, column=col_idx, value=label)
        cell.font = Font(bold=True, color=WHITE)
        cell.fill = PatternFill("solid", fgColor=NAVY)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    ws.row_dimensions[HEADER_ROW].height = 22


def _autosize_columns(ws):
    for col_idx, (_label, width) in enumerate(COLUMNS, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = width


def build_evaluation_report(evaluations: list[dict]) -> BytesIO:
    """
    Build the styled workbook.

    Parameters
    ----------
    evaluations : list of dicts, each shaped like Evaluation.to_dict():
        {student_name, session_date, tech_skills, problem_solving,
         communication, average_score, evaluator_name, comments}

    Returns
    -------
    BytesIO positioned at 0, ready to be sent as a file download.
    """
    wb = Workbook()
    ws = wb.active
    ws.title = "Evaluations"

    last_col_letter = get_column_letter(len(COLUMNS))

    _style_title_banner(ws, last_col_letter)
    _style_headers(ws)
    _autosize_columns(ws)

    # --- Data rows -------------------------------------------------
    row = DATA_START_ROW
    for record in evaluations:
        ws.cell(row=row, column=1, value=record.get("student_name") or "Unknown")
        ws.cell(row=row, column=2, value=record.get("session_date") or "")
        ws.cell(row=row, column=3, value=record.get("tech_skills"))
        ws.cell(row=row, column=4, value=record.get("problem_solving"))
        ws.cell(row=row, column=5, value=record.get("communication"))

        # Native Excel formula instead of a static number, so the sheet
        # recalculates live if a reviewer edits D/E/F in Excel.
        ws.cell(row=row, column=6, value=f"=AVERAGE(C{row}:E{row})")

        ws.cell(row=row, column=7, value=record.get("evaluator_name") or "")
        ws.cell(row=row, column=8, value=record.get("comments") or "")

        # Zebra striping + borders across the whole row.
        fill = PatternFill("solid", fgColor=ZEBRA_FILL) if (row - DATA_START_ROW) % 2 == 1 else None
        for col_idx in range(1, len(COLUMNS) + 1):
            cell = ws.cell(row=row, column=col_idx)
            cell.border = THIN_BORDER
            if fill:
                cell.fill = fill
            if col_idx in (3, 4, 5, 6):
                cell.alignment = Alignment(horizontal="center")
        row += 1

    last_data_row = row - 1

    # --- Class summary row -----------------------------------------
    summary_row = row + 1
    if last_data_row >= DATA_START_ROW:
        ws.cell(row=summary_row, column=1, value="CLASS SUMMARY").font = Font(bold=True, color=NAVY)
        ws.cell(
            row=summary_row, column=2,
            value=f'=COUNTA(A{DATA_START_ROW}:A{last_data_row}) & " students"'
        )
        ws.cell(row=summary_row, column=3, value=f"=AVERAGE(C{DATA_START_ROW}:C{last_data_row})")
        ws.cell(row=summary_row, column=4, value=f"=AVERAGE(D{DATA_START_ROW}:D{last_data_row})")
        ws.cell(row=summary_row, column=5, value=f"=AVERAGE(E{DATA_START_ROW}:E{last_data_row})")
        ws.cell(row=summary_row, column=6, value=f"=AVERAGE(F{DATA_START_ROW}:F{last_data_row})")

        for col_idx in range(1, len(COLUMNS) + 1):
            cell = ws.cell(row=summary_row, column=col_idx)
            cell.font = Font(bold=True)
            cell.fill = PatternFill("solid", fgColor="D9E5F0")
            cell.border = THIN_BORDER
            if col_idx in (3, 4, 5, 6):
                cell.alignment = Alignment(horizontal="center")

        # --- Conditional formatting on the Average Score column ----
        avg_range = f"F{DATA_START_ROW}:F{summary_row}"
        ws.conditional_formatting.add(
            avg_range,
            CellIsRule(
                operator="greaterThanOrEqual",
                formula=["4.5"],
                fill=PatternFill("solid", fgColor=GREEN_FILL),
                font=Font(color=GREEN_FONT, bold=True),
            ),
        )
        ws.conditional_formatting.add(
            avg_range,
            CellIsRule(
                operator="lessThan",
                formula=["3.0"],
                fill=PatternFill("solid", fgColor=RED_FILL),
                font=Font(color=RED_FONT, bold=True),
            ),
        )

        # --- Embedded bar chart: class skill comparison -------------
        chart = BarChart()
        chart.type = "col"
        chart.title = "Class Skill Comparison — Average Scores"
        chart.y_axis.title = "Average Rating (1–5)"
        chart.x_axis.title = "Student"
        chart.style = 10
        chart.height = 9
        chart.width = 22

        cats = Reference(ws, min_col=1, min_row=DATA_START_ROW, max_row=last_data_row)
        data_tech = Reference(ws, min_col=3, min_row=HEADER_ROW, max_row=last_data_row)
        data_prob = Reference(ws, min_col=4, min_row=HEADER_ROW, max_row=last_data_row)
        data_comm = Reference(ws, min_col=5, min_row=HEADER_ROW, max_row=last_data_row)

        chart.add_data(data_tech, titles_from_data=True)
        chart.add_data(data_prob, titles_from_data=True)
        chart.add_data(data_comm, titles_from_data=True)
        chart.set_categories(cats)

        anchor_row = summary_row + 3
        ws.add_chart(chart, f"A{anchor_row}")

    # --- Frozen panes: keep title/header visible while scrolling ---
    ws.freeze_panes = "A5"

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer
