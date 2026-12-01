import csv
import json
import os
from io import BytesIO, StringIO
from pathlib import Path
from xml.sax.saxutils import escape

from fastapi.responses import Response
from matplotlib.figure import Figure
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def attachment(content, name, mime):
    return Response(
        content, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )


def csv_text(rows):
    stream = StringIO()
    csv.writer(stream).writerows(rows)
    return stream.getvalue()


def pdf(record):
    path = os.getenv("HADAMARD_FONT", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    if not Path(path).exists():
        from matplotlib import get_data_path

        path = str(Path(get_data_path()) / "fonts/ttf/DejaVuSans.ttf")
    pdfmetrics.registerFont(TTFont("Lab", path))
    style = ParagraphStyle("Lab", fontName="Lab", fontSize=10, leading=15, wordWrap="CJK")
    title = ParagraphStyle("LabTitle", parent=style, fontSize=20, leading=26)
    content = [Paragraph(f"Hadamard Lab · Эксперимент № {record['id']}", title), Spacer(1, 16)]
    for label, value in [
        ("Параметры запуска", record["settings"]),
        (
            "Свойства кода",
            {k: v for k, v in (record["parameters"] or {}).items() if k not in {"weights", "distances"}},
        ),
    ]:
        content.append(Paragraph(label, style))
        for key, item in value.items():
            content.append(Paragraph(escape(f"{key} = {json.dumps(item, ensure_ascii=False)}"), style))
        content.append(Spacer(1, 10))
    rows = record["results"]
    if rows:
        columns = ["x", "trials", "ber_before", "ber_after", "fer", "success", "decode_us"]
        table = Table(
            [["Условие", "Испыт.", "BER канала", "BER итог", "FER", "Успех", "мкс / блок"]]
            + [[f"{row[key]:.5g}" if row[key] is not None else "—" for key in columns] for row in rows],
            repeatRows=1,
        )
        table.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, -1), "Lab"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dce8f8")),
                ]
            )
        )
        fig = Figure(figsize=(7, 3))
        axes = fig.subplots()
        for key in ("ber_before", "ber_after", "fer"):
            axes.plot([r["x"] for r in rows], [r[key] for r in rows], "o-", label=key)
        axes.legend()
        axes.grid(alpha=0.3)
        axes.set_xlabel(record["settings"]["channel"]["model"])
        chart = BytesIO()
        fig.savefig(chart, format="png", dpi=130, bbox_inches="tight")
        chart.seek(0)
        first = rows[0]
        content += [
            table,
            Spacer(1, 16),
            Image(chart, width=450, height=193),
            Paragraph(
                f"При первом значении параметра BER после декодирования "
                f"составил {first['ber_after']:.5g}, FER — {first['fer']:.5g}. "
                "Оценки получены на конечной выборке. "
                "Нулевая оценка означает отсутствие ошибок в этой выборке.",
                style,
            ),
        ]
    else:
        content.append(Paragraph("Накопленных результатов пока нет.", style))
    stream = BytesIO()
    SimpleDocTemplate(stream).build(content)
    return stream.getvalue()
