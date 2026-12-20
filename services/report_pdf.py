"""Grade report as a PDF, in the same "sage and paper" look as the web pages.

build_grade_report(class_info, grades, statistics) -> PDF bytes.
Uses ReportLab's built-in fonts (Times for headings, Helvetica for text),
so no font files are needed on the server.
"""
import io
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

# Same colours as app/static/css/style.css (light theme)
PAPER = colors.HexColor("#f5f2ea")
CARD = colors.HexColor("#fffdf8")
INK = colors.HexColor("#23302a")
MUTED = colors.HexColor("#6a7369")
LINE = colors.HexColor("#e3ddcf")
ACCENT = colors.HexColor("#3f6e55")
HERO = colors.HexColor("#2f5a43")
GOOD_SOFT = colors.HexColor("#e3efe5")
GOOD_INK = colors.HexColor("#2f6a47")
BAD = colors.HexColor("#c0674f")
BAD_SOFT = colors.HexColor("#f7e3dc")
BAD_INK = colors.HexColor("#9c4430")
BAR = colors.HexColor("#8fb39b")

GRADES = ("1.00", "1.25", "1.50", "1.75", "2.00", "2.25", "2.50", "2.75", "3.00", "5.00")

TITLE = ParagraphStyle("title", fontName="Times-Bold", fontSize=22, leading=26, textColor=INK)
H2 = ParagraphStyle("h2", fontName="Times-Bold", fontSize=13, leading=16, textColor=INK, spaceBefore=4, spaceAfter=6)
BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=9, leading=12, textColor=INK)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=7.5, leading=10, textColor=MUTED)
EYEBROW = ParagraphStyle("eyebrow", parent=BODY, fontName="Helvetica-Bold", fontSize=8, textColor=ACCENT)
KPI_LABEL = ParagraphStyle("kpi_label", parent=BODY, fontSize=7.5, textColor=MUTED)
KPI_VALUE = ParagraphStyle("kpi_value", parent=BODY, fontName="Helvetica-Bold", fontSize=17, leading=20)
CELL_NUM = ParagraphStyle("cell_num", parent=BODY, alignment=TA_RIGHT)


class GradeBars(Flowable):
    """Bar chart of students per final grade, drawn with shapes (no image service)."""

    def __init__(self, counts, width, height=48 * mm):
        super().__init__()
        self.counts = counts
        self.width = width
        self.height = height

    def draw(self):
        canvas = self.canv
        bottom, top_pad = 7 * mm, 6 * mm
        usable = self.height - bottom - top_pad
        gap = 4 * mm
        bar_width = (self.width - gap * (len(GRADES) - 1)) / len(GRADES)
        highest = max(1, max(self.counts.values()))
        canvas.setStrokeColor(LINE)
        canvas.line(0, bottom, self.width, bottom)
        for index, label in enumerate(GRADES):
            count = self.counts.get(label, 0)
            x = index * (bar_width + gap)
            bar_height = max(1, usable * count / highest)
            canvas.setFillColor(BAD if label == "5.00" else BAR)
            canvas.roundRect(x, bottom, bar_width, bar_height, 1.5, stroke=0, fill=1)
            canvas.setFillColor(INK)
            canvas.setFont("Helvetica-Bold", 8)
            canvas.drawCentredString(x + bar_width / 2, bottom + bar_height + 2, str(count))
            canvas.setFillColor(MUTED)
            canvas.setFont("Helvetica", 7.5)
            canvas.drawCentredString(x + bar_width / 2, bottom - 10, label)


def _pill(grade, remark):
    failed = remark != "Passed"
    return Paragraph(
        f'<font color="{(BAD_INK if failed else GOOD_INK).hexval().replace("0x", "#")}"><b>{grade:.2f}</b></font>',
        ParagraphStyle("pill", parent=BODY, alignment=1),
    ), failed


def _kpi(label, value, note):
    return [Paragraph(label, KPI_LABEL), Paragraph(value, KPI_VALUE), Paragraph(note, SMALL)]


def _page(canvas, doc, class_info, generated):
    """Paper background, green header band and footer on every page."""
    width, height = A4
    canvas.saveState()
    canvas.setFillColor(PAPER)
    canvas.rect(0, 0, width, height, stroke=0, fill=1)
    canvas.setFillColor(HERO)
    canvas.rect(0, height - 16 * mm, width, 16 * mm, stroke=0, fill=1)
    canvas.setFillColor(colors.white)
    canvas.setFont("Times-Bold", 12)
    canvas.drawString(18 * mm, height - 10 * mm, "Class Record")
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#c8d6cb"))
    canvas.drawString(43 * mm, height - 10 * mm, "Grade Computation Analyzer")
    canvas.drawRightString(width - 18 * mm, height - 10 * mm, f"{class_info['code']} · Grade report")
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 7.5)
    canvas.drawString(18 * mm, 10 * mm, f"Generated {generated} · ELEC 4 CS-01 Class Record and Grade Computation Analyzer")
    canvas.drawRightString(width - 18 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


def build_grade_report(class_info, grades, statistics, generated=None):
    """Return the PDF as bytes. grades: rows from the grades table with student names."""
    generated = generated or datetime.now().strftime("%B %d, %Y %I:%M %p")
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=24 * mm, bottomMargin=18 * mm,
        title=f"Grade report {class_info['code']}", author="Class Record Analyzer",
    )
    width = doc.width
    story = [
        Paragraph(f"{class_info['code']} · {class_info.get('instructor_name', '')}", EYEBROW),
        Spacer(1, 2),
        Paragraph(class_info["name"], TITLE),
        Spacer(1, 3),
        Paragraph("Final grades computed from recorded scores and this class's grading criteria.", SMALL),
        Spacer(1, 8),
    ]

    graded = statistics.get("graded", statistics["count"])
    kpis = Table([[
        _kpi("Graded / total", f"{graded} / {statistics['count']}", f"{statistics['passed']} passed · {statistics['failed']} failed · {statistics.get('inc', 0)} INC"),
        _kpi("Class average", f"{statistics['average']:.2f}%", f"Std. dev. {statistics['std_dev']:.2f}") if graded else _kpi("Class average", "-", "No completed grades"),
        _kpi("Pass rate", f"{statistics['pass_rate']:.0f}%", "Passing mark is 75%") if graded else _kpi("Pass rate", "-", "No completed grades"),
        _kpi("Highest / lowest", f"{statistics['highest']:.1f} / {statistics['lowest']:.1f}", "Final percentage") if graded else _kpi("Highest / lowest", "-", "No completed grades"),
    ]], colWidths=[width / 4] * 4, hAlign="LEFT")
    kpis.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CARD),
        ("BOX", (0, 0), (0, 0), 0.6, LINE), ("BOX", (1, 0), (1, 0), 0.6, LINE),
        ("BOX", (2, 0), (2, 0), 0.6, LINE), ("BOX", (3, 0), (3, 0), 0.6, LINE),
        ("LINEABOVE", (0, 0), (-1, 0), 2.2, ACCENT),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story += [kpis, Spacer(1, 12)]

    counts = {label: 0 for label in GRADES}
    for row in grades:
        if row["remark"] == "INC":
            continue
        label = f"{float(row['grade']):.2f}"
        counts[label] = counts.get(label, 0) + 1
    chart = Table([[Paragraph("Grade distribution", H2)], [GradeBars(counts, width - 20)]], colWidths=[width], hAlign="LEFT")
    chart.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CARD), ("BOX", (0, 0), (-1, -1), 0.6, LINE),
        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story += [chart, Spacer(1, 12), Paragraph("Students", H2)]

    header = ["#", "Student", "Midterm %", "Final term %", "Final %", "Grade", "Remark"]
    rows = [header]
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#ece6d8")),
        ("TEXTCOLOR", (0, 0), (-1, 0), MUTED),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("ALIGN", (2, 0), (5, -1), "RIGHT"), ("ALIGN", (5, 0), (5, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
        ("BOX", (0, 0), (-1, -1), 0.6, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    ordered = sorted(grades, key=lambda row: (row["student_name"].split(" ")[-1], row["student_name"]))
    for number, row in enumerate(ordered, 1):
        pill, failed = _pill(float(row["grade"]), row["remark"])
        pending = row["remark"] == "INC"
        rows.append([
            str(number),
            Paragraph(f"<b>{row['student_name']}</b><br/><font size=7 color='#6a7369'>{row['student_username']}</font>", BODY),
            f"{float(row['midterm_percentage']):.2f}",
            f"{float(row['final_term_percentage']):.2f}",
            "-" if pending else f"{float(row['final_percentage']):.2f}",
            "-" if pending else pill,
            row["remark"],
        ])
        line = len(rows) - 1
        style.append(("BACKGROUND", (0, line), (-1, line), CARD))
        style.append(("BACKGROUND", (5, line), (5, line), PAPER if pending else BAD_SOFT if failed else GOOD_SOFT))
        style.append(("TEXTCOLOR", (6, line), (6, line), INK if pending else BAD_INK if failed else GOOD_INK))
        style.append(("FONTNAME", (4, line), (4, line), "Helvetica-Bold"))
    table = Table(rows, colWidths=[8 * mm, width - 102 * mm, 20 * mm, 22 * mm, 18 * mm, 16 * mm, 18 * mm], repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle(style))
    story += [table, Spacer(1, 10), Paragraph(
        "Grade scale: 1.00 to 3.00 passing, 5.00 failed. INC = incomplete, excluded from statistics. Term % = class standing, exam and project by the class weights; "
        "final % = midterm and final term by the term weights.", SMALL)]

    doc.build(story, onFirstPage=lambda c, d: _page(c, d, class_info, generated),
              onLaterPages=lambda c, d: _page(c, d, class_info, generated))
    return buffer.getvalue()
