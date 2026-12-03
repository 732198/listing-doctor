"""PDF export for the publish pack and house manual (fpdf2, built-in fonts only).

Built-in PDF fonts only cover Latin-1, so typographic characters are swapped for plain ones
and anything else is replaced rather than crashing the export.
"""
from __future__ import annotations

from fpdf import FPDF

SWAPS = {"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-",
         "…": "...", "→": "->", " ": " "}


def latin1(text: str) -> str:
    for a, b in SWAPS.items():
        text = text.replace(a, b)
    return text.encode("latin-1", "replace").decode("latin-1")


def text_to_pdf(title: str, body: str) -> bytes:
    pdf = FPDF(format="Letter")
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.set_margins(18, 18, 18)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.multi_cell(0, 9, latin1(title), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    for line in body.splitlines():
        heading = line.isupper() and line.strip() != ""
        pdf.set_font("Helvetica", "B" if heading else "", 12 if heading else 10.5)
        if heading:
            pdf.ln(2)
        pdf.multi_cell(0, 6 if not heading else 7, latin1(line) or " ", new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())
