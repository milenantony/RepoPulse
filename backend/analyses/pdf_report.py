import re
from html import escape
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .reporting import report_sections, score_summary


INK = colors.HexColor("#0A0E17")
MINT = colors.HexColor("#086945")
LINE = colors.HexColor("#D9E3EA")


def pdf_text(value):
    printable = re.sub(r"[\x00-\x1f\x7f]", " ", value)
    return escape(printable.translate(str.maketrans("–—‑", "---")))


def page_footer(canvas, document):
    canvas.setStrokeColor(LINE)
    canvas.line(document.leftMargin, 45, A4[0] - document.rightMargin, 45)
    canvas.setFillColor(colors.HexColor("#334155"))
    canvas.setFont("Helvetica", 9)
    canvas.drawString(document.leftMargin, 30, "RepoPulse")
    canvas.drawRightString(A4[0] - document.rightMargin, 30, f"Page {document.page}")


def render_pdf(report):
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=A4, title=f"RepoPulse report for {report['repository']}",
        author="RepoPulse", leftMargin=48, rightMargin=48, topMargin=48, bottomMargin=62,
    )
    styles = getSampleStyleSheet()
    styles["Title"].alignment = 0
    styles["Title"].fontName = "Times-Roman"
    styles["Title"].fontSize = 28
    styles["Title"].leading = 30
    styles["Title"].textColor = INK
    styles["Heading2"].textColor = INK
    styles["Heading2"].spaceBefore = 13
    styles["Heading2"].spaceAfter = 6
    styles["BodyText"].leading = 14
    styles["BodyText"].spaceAfter = 7
    styles["Heading3"].textColor = MINT
    styles["Heading3"].leading = 15
    styles["Heading3"].spaceBefore = 0
    styles["Heading3"].spaceAfter = 0
    caption = ParagraphStyle("Summary caption", parent=styles["Normal"], fontSize=9, textColor=INK)

    summary = Table([[
        [Paragraph(pdf_text(label), caption), Paragraph(pdf_text(value), styles["Heading3"])]
        for label, value in score_summary(report)
    ]], colWidths=[(document.width - 12) / 3] * 3, hAlign="LEFT")
    summary.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#EEF6F3")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("INNERGRID", (0, 0), (-1, -1), .7, LINE),
    ]))

    contents = [
        Paragraph("REPOPULSE REPORT", styles["Heading3"]),
        Paragraph(pdf_text(report["repository"].removeprefix("https://github.com/")), styles["Title"]),
        Paragraph(pdf_text(
            f"{report['mode'].title()} mode. Sampled {report['score']['as_of']}. "
            f"Scoring v{report['score']['scoring_version']}."
        ), styles["BodyText"]),
        Spacer(1, 5),
        summary,
        Spacer(1, 3),
    ]
    for title, entries in report_sections(report):
        contents.append(Paragraph(pdf_text(title), styles["Heading2"]))
        for text, evidence in entries:
            links = " ".join(
                f'<link href="{pdf_text(link["url"])}" color="#086945">{pdf_text(link["id"])}</link>'
                for link in evidence
            )
            body = pdf_text(text)
            if links:
                body += f"<br/>Evidence {links}"
            contents.append(KeepTogether([Paragraph(body, styles["BodyText"])]))
    document.build(contents, onFirstPage=page_footer, onLaterPages=page_footer)
    return buffer.getvalue()
