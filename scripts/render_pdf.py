"""Single-column fallback for machines without a working TeX installation."""

from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def render(target, record):
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(
        str(target),
        pagesize=letter,
        leftMargin=40,
        rightMargin=40,
        topMargin=34,
        bottomMargin=34,
    )
    flow = []

    def para(text, style="BodyText"):
        if text:
            flow.append(Paragraph(escape(text), styles[style]))

    contact = record["contact"]
    para(contact.get("name"), "Title")
    para(" | ".join(v for k, v in contact.items() if v and k != "name"))
    para(record.get("summary"))
    if record["skills"]:
        para("Skills", "Heading2")
        for area, items in record["skills"].items():
            para(area + " — " + ", ".join(items))
    for group in ("experience", "education", "projects", "leadership", "awards", "certifications"):
        if not record.get(group):
            continue
        para(group.title(), "Heading2")
        for row in record[group]:
            if isinstance(row, str):
                para(row)
                continue
            para(
                " | ".join(str(v) for k, v in row.items() if isinstance(v, str) and v),
                "Heading3",
            )
            for bullet in row.get("bullets", []):
                para("• " + bullet)
            flow.append(Spacer(1, 4))
    doc.build(flow)
