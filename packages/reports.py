from io import BytesIO
from pathlib import Path

from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas


def pdf(title, lines):
    if "OT" not in pdfmetrics.getRegisteredFontNames():
        path = next(
            p
            for p in [
                "C:/Windows/Fonts/arial.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/System/Library/Fonts/Supplemental/Arial.ttf",
            ]
            if Path(p).exists()
        )
        pdfmetrics.registerFont(TTFont("OT", path))
    output = BytesIO()
    page = Canvas(output, pagesize=(595, 842))
    page.setTitle(title)
    y = 0
    for line in [title, *lines]:
        for part in simpleSplit(line, "OT", 11, 500):
            if y < 60:
                if y:
                    page.showPage()
                page.setFillColorRGB(0.36, 0.24, 0.86)
                page.setFont("OT", 20)
                page.drawString(42, 790, "OpenTube")
                page.setFillColorRGB(0.09, 0.1, 0.2)
                page.setFont("OT", 11)
                y = 745
            page.drawString(42, y, part)
            y -= 16
        y -= 8
    page.save()
    return output.getvalue()


def line(v):
    views = v["views"] if v["views"] is not None else "—"
    ratio = f"{v['score']:.2f}×" if v.get("score") is not None else "—"
    link = (
        "https://youtu.be/" + v["id"]
        if not v["id"].startswith(("sample", "csv-"))
        else ("[CSV]" if v["id"].startswith("csv-") else "[Demo]")
    )
    return f"{v['title']}  ·  {views}  ·  {ratio}  ·  {link}"
