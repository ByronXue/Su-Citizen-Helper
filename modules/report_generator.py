"""
报告生成模块 - 支持 Word 和 PDF 导出
"""
from io import BytesIO
from typing import List, Dict, Any
from pathlib import Path
import os

from docx import Document as DocxDocument
from docx.shared import Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

import reportlab
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Image
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont


_CHINESE_FONT_NAME = "SimHei"


def _ensure_chinese_font() -> str:
    """
    注册中文字体，避免 PDF 中中文变成方块。
    优先使用 Windows 系统中的黑体等字体。
    返回可用的字体名；若失败则返回默认字体名。
    """
    # 已注册过直接返回
    if _CHINESE_FONT_NAME in pdfmetrics.getRegisteredFontNames():
        return _CHINESE_FONT_NAME

    candidates = [
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simkai.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                pdfmetrics.registerFont(TTFont(_CHINESE_FONT_NAME, path))
                return _CHINESE_FONT_NAME
            except Exception:
                continue
    # 回退到 ReportLab 默认字体
    return "Helvetica"


def _add_heading(doc, text: str, level: int = 1):
    """添加 Word 标题"""
    doc.add_heading(text, level=level)


def _add_paragraph(doc, text: str):
    """添加 Word 段落"""
    doc.add_paragraph(text)


def _add_table_to_docx(doc, headers: List[str], rows: List[List[Any]]):
    """向 Word 文档添加表格"""
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Table Grid"
    for i, h in enumerate(headers):
        table.rows[0].cells[i].text = str(h)
    for ri, row in enumerate(rows):
        for ci, cell in enumerate(row):
            if ci < len(table.rows[ri + 1].cells):
                table.rows[ri + 1].cells[ci].text = str(cell) if cell is not None else ""
    return table


def _build_chart_image(kind: str, headers: List[str], rows: List[List[Any]]) -> BytesIO:
    """
    根据表头和数据生成简单图表，返回 PNG 图片字节流
    kind: bar / line / pie
    """
    buf = BytesIO()
    if not headers or not rows:
        return buf

    x = [str(r[0]) for r in rows]
    # 取第一个数值列，若不是数值也强制转 float 失败则跳过
    y_raw = [r[1] for r in rows]
    try:
        y = [float(v) for v in y_raw]
    except Exception:
        return buf

    plt.figure(figsize=(5, 3))
    if kind == "pie":
        plt.pie(y, labels=x, autopct="%1.1f%%")
    elif kind == "line":
        plt.plot(x, y, marker="o")
    else:
        plt.bar(x, y)
    plt.xticks(rotation=45, ha="right")
    plt.tight_layout()
    plt.savefig(buf, format="png")
    plt.close()
    buf.seek(0)
    return buf


def generate_word_report(
    title: str,
    sections: List[Dict],
) -> BytesIO:
    """
    生成 Word 报告
    sections: [{"title": str, "content": str|list, "type": "text"|"table"|"qa"}]
    """
    doc = DocxDocument()
    doc.add_heading(title, 0)

    for sec in sections:
        sec_title = sec.get("title", "")
        if sec_title:
            _add_heading(doc, sec_title, level=2)

        content = sec.get("content")
        sec_type = sec.get("type", "text")

        if sec_type == "text":
            _add_paragraph(doc, content or "")
        elif sec_type == "table" and isinstance(content, (list, tuple)):
            if len(content) >= 2:
                headers = content[0]
                rows = content[1:]
                _add_table_to_docx(doc, headers, rows)
            else:
                _add_paragraph(doc, str(content))
        elif sec_type == "qa" and isinstance(content, list):
            for qa in content:
                q = qa.get("question", "")
                a = qa.get("answer", "")
                _add_paragraph(doc, f"问：{q}")
                _add_paragraph(doc, f"答：{a}")
                _add_paragraph(doc, "")
        elif sec_type == "chart" and isinstance(content, dict):
            kind = content.get("kind", "bar")
            headers = content.get("headers") or []
            rows = content.get("rows") or []
            img_buf = _build_chart_image(kind, headers, rows)
            if img_buf.getbuffer().nbytes > 0:
                doc.add_picture(img_buf, width=Inches(5.5))

    buf = BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf


def generate_pdf_report(
    title: str,
    sections: List[Dict],
) -> BytesIO:
    """生成 PDF 报告（支持中文）"""
    font_name = _ensure_chinese_font()
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=inch, leftMargin=inch)
    styles = getSampleStyleSheet()
    story = []

    title_style = ParagraphStyle(
        name="CustomTitle",
        parent=styles["Heading1"],
        fontSize=18,
        spaceAfter=12,
        fontName=font_name,
    )
    story.append(Paragraph(title, title_style))
    story.append(Spacer(1, 12))

    for sec in sections:
        sec_title = sec.get("title", "")
        if sec_title:
            heading_style = ParagraphStyle(
                name="CustomHeading2",
                parent=styles["Heading2"],
                fontName=font_name,
            )
            story.append(Paragraph(sec_title, heading_style))
            story.append(Spacer(1, 6))

        content = sec.get("content")
        sec_type = sec.get("type", "text")

        if sec_type == "text":
            normal_style = ParagraphStyle(
                name="CustomNormal",
                parent=styles["Normal"],
                fontName=font_name,
            )
            story.append(Paragraph((content or "").replace("\n", "<br/>"), normal_style))
        elif sec_type == "table" and isinstance(content, (list, tuple)) and len(content) >= 2:
            headers = content[0]
            rows = content[1:]
            data = [headers] + [[str(c) for c in row] for row in rows]
            t = Table(data)
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.grey),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("FONTNAME", (0, 0), (-1, -1), font_name),
                ("FONTSIZE", (0, 0), (-1, 0), 10),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
                ("BACKGROUND", (0, 1), (-1, -1), colors.beige),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
            ]))
            story.append(t)
        elif sec_type == "qa" and isinstance(content, list):
            qa_style = ParagraphStyle(
                name="CustomQANormal",
                parent=styles["Normal"],
                fontName=font_name,
            )
            for qa in content:
                q = qa.get("question", "")
                a = qa.get("answer", "").replace("\n", "<br/>")
                story.append(Paragraph(f"<b>问：</b>{q}", qa_style))
                story.append(Paragraph(f"<b>答：</b>{a}", qa_style))
                story.append(Spacer(1, 6))
        elif sec_type == "chart" and isinstance(content, dict):
            kind = content.get("kind", "bar")
            headers = content.get("headers") or []
            rows = content.get("rows") or []
            img_buf = _build_chart_image(kind, headers, rows)
            if img_buf.getbuffer().nbytes > 0:
                img = Image(img_buf, width=5 * inch)
                story.append(img)

        story.append(Spacer(1, 12))

    doc.build(story)
    buf.seek(0)
    return buf
