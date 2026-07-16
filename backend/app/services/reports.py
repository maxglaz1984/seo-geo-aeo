"""Формирование отчётов о видимости в форматах XLSX и PDF (ФТ-12, раздел 2.7).

Отчёт сводит текущее состояние проекта: интегральный индекс VVI и его группы,
ключевые показатели видимости, присутствие в ИИ-ответах и приоритезированные
рекомендации. Возвращаются байты файла и имя — маршрут отдаёт их как вложение.
"""
from datetime import datetime, timezone
from io import BytesIO

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.kpi.catalog import GROUP_NAMES
from app.models import Project, RecStatus, Recommendation
from app.services import analytics


def _report_data(db: Session, project: Project) -> dict:
    """Единый срез данных, из которого собирается отчёт в любом формате."""
    dashboard = analytics.dashboard_payload(db, project)
    vvi = dashboard["vvi"]["current"]
    ai = analytics.ai_answers_summary(db, project.id, period_days=30)
    recs = db.scalars(
        select(Recommendation)
        .where(Recommendation.project_id == project.id,
               Recommendation.status.in_([RecStatus.new, RecStatus.in_progress]))
        .order_by(Recommendation.priority.desc())
    ).all()
    quality = dashboard["vvi"].get("quality") or {}
    return {
        "generated_at": datetime.now(timezone.utc),
        "project": project,
        "vvi": vvi,
        "reliable": quality.get("reliable", True),
        "top10": dashboard["top10_count"],
        "avg_position": dashboard["avg_position"],
        "ai": ai,
        "recommendations": recs,
    }


def _filename(project: Project, ext: str) -> str:
    date = datetime.now(timezone.utc).date().isoformat()
    safe = project.domain.replace("/", "_")
    return f"vvi-report_{safe}_{date}.{ext}"


def build_xlsx(db: Session, project: Project) -> tuple[bytes, str]:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    data = _report_data(db, project)
    wb = Workbook()
    head_fill = PatternFill("solid", fgColor="1F4E78")
    head_font = Font(bold=True, color="FFFFFF")
    title_font = Font(bold=True, size=13)

    def header_row(ws, row, titles):
        for col, title in enumerate(titles, start=1):
            cell = ws.cell(row=row, column=col, value=title)
            cell.fill = head_fill
            cell.font = head_font

    # Лист «Сводка»
    ws = wb.active
    ws.title = "Сводка"
    ws["A1"] = f"Отчёт о видимости — {project.name} ({project.domain})"
    ws["A1"].font = title_font
    ws["A2"] = f"Сформирован: {data['generated_at']:%d.%m.%Y %H:%M} UTC"
    if not data["reliable"]:
        ws["A3"] = "Внимание: индекс помечен признаком «неполные данные»"
        ws["A3"].font = Font(color="C00000", italic=True)

    header_row(ws, 5, ["Показатель", "Значение", "Δ за период"])
    vvi = data["vvi"]
    rows = [
        ("Индекс VVI", vvi["vvi"], vvi["delta_month"]),
        ("Запросов в ТОП-10", data["top10"]["value"], data["top10"]["delta"]),
        ("Средняя позиция", data["avg_position"]["value"], data["avg_position"]["delta"]),
        ("Присутствие в ИИ-ответах, %", data["ai"]["citation_share"], None),
    ]
    for i, (name, value, delta) in enumerate(rows, start=6):
        ws.cell(row=i, column=1, value=name)
        ws.cell(row=i, column=2, value=value)
        ws.cell(row=i, column=3, value=delta)

    start = 6 + len(rows) + 1
    ws.cell(row=start, column=1, value="Групповые агрегаты Ĝg").font = Font(bold=True)
    header_row(ws, start + 1, ["Группа", "Балл (0–100)"])
    for i, (group, name) in enumerate(GROUP_NAMES.items(), start=start + 2):
        ws.cell(row=i, column=1, value=name)
        ws.cell(row=i, column=2, value=vvi["groups"].get(group))
    ws.column_dimensions["A"].width = 44
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["C"].width = 14

    # Лист «Рекомендации»
    ws2 = wb.create_sheet("Рекомендации")
    header_row(ws2, 1, ["Приоритет", "Группа", "Действие", "Показатель",
                        "Факт", "Цель", "Ожидаемый эффект"])
    for i, r in enumerate(data["recommendations"], start=2):
        ws2.cell(row=i, column=1, value=round(r.priority, 2))
        ws2.cell(row=i, column=2, value=GROUP_NAMES.get(r.group.value, r.group.value))
        ws2.cell(row=i, column=3, value=r.title)
        ws2.cell(row=i, column=4, value=r.metric_code)
        ws2.cell(row=i, column=5, value=r.fact_value)
        ws2.cell(row=i, column=6, value=r.target_value)
        ws2.cell(row=i, column=7, value=r.expected_effect)
    for col, width in zip("ABCDEFG", (10, 26, 52, 22, 10, 10, 16)):
        ws2.column_dimensions[col].width = width

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue(), _filename(project, "xlsx")


def _register_cyrillic_font() -> str:
    """Регистрирует TTF-шрифт с кириллицей и возвращает его имя.

    Встроенные шрифты reportlab (Helvetica) кириллицу не содержат — без TTF
    русский текст в PDF вышел бы пустыми прямоугольниками. Если шрифт в системе
    не найден, возвращается Helvetica: отчёт всё равно сформируется (латиница и
    цифры отобразятся), а не завершится ошибкой.
    """
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    if "DejaVu" in pdfmetrics.getRegisteredFontNames():
        return "DejaVu"
    for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf"):
        try:
            pdfmetrics.registerFont(TTFont("DejaVu", path))
            pdfmetrics.registerFont(TTFont("DejaVu-Bold", path.replace(".ttf", "-Bold.ttf")))
            pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold")
            return "DejaVu"
        except Exception:
            continue
    return "Helvetica"


def build_pdf(db: Session, project: Project) -> tuple[bytes, str]:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    font = _register_cyrillic_font()
    bold_font = "DejaVu-Bold" if font == "DejaVu" else "Helvetica-Bold"
    data = _report_data(db, project)
    vvi = data["vvi"]
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title="Отчёт о видимости",
                            leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm)
    styles = getSampleStyleSheet()
    for style_name in ("Title", "Normal", "Heading2", "BodyText"):
        styles[style_name].fontName = bold_font if style_name in ("Title", "Heading2") else font
    story = [
        Paragraph(f"Отчёт о видимости — {project.name}", styles["Title"]),
        Paragraph(f"{project.domain}, регион: {project.region}", styles["Normal"]),
        Paragraph(f"Сформирован: {data['generated_at']:%d.%m.%Y %H:%M} UTC", styles["Normal"]),
        Spacer(1, 8 * mm),
    ]
    if not data["reliable"]:
        story.append(Paragraph(
            "<font color='red'>Внимание: индекс помечен признаком «неполные данные».</font>",
            styles["Normal"]))
        story.append(Spacer(1, 4 * mm))

    def table(rows, widths):
        t = Table(rows, colWidths=widths)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E78")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), bold_font),
            ("FONTNAME", (0, 1), (-1, -1), font),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B4C6DC")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EEF3FA")]),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        return t

    def fmt(x):
        return "—" if x is None else (f"{x:g}" if isinstance(x, (int, float)) else str(x))

    summary = [["Показатель", "Значение", "Δ за период"],
               ["Индекс VVI", fmt(vvi["vvi"]), fmt(vvi["delta_month"])],
               ["Запросов в ТОП-10", fmt(data["top10"]["value"]), fmt(data["top10"]["delta"])],
               ["Средняя позиция", fmt(data["avg_position"]["value"]), fmt(data["avg_position"]["delta"])],
               ["Присутствие в ИИ-ответах, %", fmt(data["ai"]["citation_share"]), "—"]]
    story += [Paragraph("Ключевые показатели", styles["Heading2"]),
              table(summary, [80 * mm, 45 * mm, 45 * mm]), Spacer(1, 6 * mm)]

    groups = [["Группа", "Балл (0–100)"]]
    groups += [[name, fmt(vvi["groups"].get(g))] for g, name in GROUP_NAMES.items()]
    story += [Paragraph("Групповые агрегаты", styles["Heading2"]),
              table(groups, [120 * mm, 50 * mm]), Spacer(1, 6 * mm)]

    if data["recommendations"]:
        rec_rows = [["Приоритет", "Группа", "Действие"]]
        for r in data["recommendations"][:12]:
            rec_rows.append([f"{r.priority:.2f}",
                             GROUP_NAMES.get(r.group.value, r.group.value),
                             Paragraph(r.title, styles["BodyText"])])
        story += [Paragraph("Приоритезированные рекомендации", styles["Heading2"]),
                  table(rec_rows, [24 * mm, 40 * mm, 106 * mm])]

    doc.build(story)
    return buffer.getvalue(), _filename(project, "pdf")


def build_report(db: Session, project: Project, fmt: str) -> tuple[bytes, str, str]:
    """Возвращает (байты, имя файла, MIME) отчёта в запрошенном формате."""
    if fmt == "xlsx":
        content, name = build_xlsx(db, project)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif fmt == "pdf":
        content, name = build_pdf(db, project)
        media = "application/pdf"
    else:
        raise ValueError(f"Неподдерживаемый формат отчёта: {fmt}")
    return content, name, media
