"""Thesis to Word and PDF, from Markdown."""

import logging
import re
import subprocess
import unicodedata
from base64 import b64encode
from dataclasses import dataclass, field
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from markdown_it import MarkdownIt
from markdown_it.tree import SyntaxTreeNode

from app.errors import AppError

logging.getLogger("weasyprint.progress").setLevel(logging.WARNING)
_md = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffe\uffff]")


@dataclass
class Run:
    text: str
    bold: bool = False
    italic: bool = False
    code: bool = False
    image: str = ""  # the link of a picture; text is then its description


@dataclass
class Block:
    kind: str  # heading | para | quote | code | item | table | rule
    runs: list[Run] = field(default_factory=list)
    level: int = 0
    marker: str = ""
    rows: list[list[list[Run]]] = field(default_factory=list)


@dataclass
class Section:
    title: str
    blocks: list[Block]


@dataclass
class Thesis:
    title: str
    author: str
    affiliation: str
    abstract: str
    sections: list[Section]
    images: dict[str, bytes] = field(default_factory=dict)  # link -> PNG or JPEG


def _runs(node, bold=False, italic=False) -> list[Run]:
    out = []
    for n in node.children:
        if n.type == "text":
            out.append(Run(n.content, bold, italic))
        elif n.type == "code_inline":
            out.append(Run(n.content, bold, italic, True))
        elif n.type in ("softbreak", "hardbreak"):
            out.append(Run("\n" if n.type == "hardbreak" else " "))
        elif n.type == "image":
            out.append(Run(n.content, bold, italic, image=str(n.attrs.get("src", ""))))
        elif n.type == "link":
            inner = _runs(n, bold, italic)
            href = str(n.attrs.get("href", ""))
            out += inner
            if href.startswith("http") and href != "".join(r.text for r in inner):
                out.append(Run(f" ({href})", bold, italic))
        else:
            out += _runs(n, bold or n.type == "strong", italic or n.type == "em")
    return out


def _walk(node, out: list[Block], level: int = 0, quote: bool = False) -> None:
    for n in node.children:
        if n.type == "heading":
            out.append(Block("heading", _runs(n.children[0]), level=int(n.tag[1])))
        elif n.type == "paragraph":
            out.append(Block("quote" if quote else "para", _runs(n.children[0]), level=level))
        elif n.type in ("bullet_list", "ordered_list"):
            number = int(n.attrs.get("start", 1))
            for item in n.children:
                inner: list[Block] = []
                _walk(item, inner, level + 1, quote)
                if not inner or inner[0].kind not in ("para", "quote"):
                    inner.insert(0, Block("item", level=level + 1))
                inner[0].kind = "item"
                inner[0].marker = "•" if n.type == "bullet_list" else f"{number}."
                number += 1
                out += inner
        elif n.type == "blockquote":
            _walk(n, out, level, True)
        elif n.type in ("fence", "code_block"):
            out.append(Block("code", [Run(n.content.rstrip("\n"), code=True)]))
        elif n.type == "table":
            rows = [[_runs(cell.children[0]) if cell.children else [] for cell in row.children]
                    for part in n.children for row in part.children]
            out.append(Block("table", rows=rows))
        elif n.type == "hr":
            out.append(Block("rule"))
        else:
            _walk(n, out, level, quote)


def parse(markdown: str) -> list[Block]:
    blocks: list[Block] = []
    _walk(SyntaxTreeNode(_md.parse(_CONTROL.sub("", markdown))), blocks)
    return blocks


def _missing_picture(run: Run) -> str:
    return f"[Picture not found: {run.text or 'no description'}]"


def _right_to_left(text: str) -> bool:
    """By the first letter that has a direction, as browsers do."""
    return next((unicodedata.bidirectional(c) in ("R", "AL") for c in text
                 if unicodedata.bidirectional(c) in ("L", "R", "AL")), False)


def to_docx(thesis: Thesis) -> bytes:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt

    doc = Document()
    doc.core_properties.title, doc.core_properties.author = thesis.title[:255], thesis.author[:255]
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "Times New Roman", Pt(12)
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.space_after = Pt(8)

    def picture(par, r):
        shape = par.add_run().add_picture(BytesIO(thesis.images[r.image]))
        scale = min(1, Inches(6) / shape.width, Inches(8) / shape.height)
        shape.width, shape.height = int(shape.width * scale), int(shape.height * scale)
        shape._inline.docPr.set("descr", _CONTROL.sub("", r.text))

    def add(par, runs, bold=False):
        rtl = _right_to_left("".join(r.text for r in runs))
        if rtl:
            par._p.get_or_add_pPr().append(OxmlElement("w:bidi"))
        for r in runs:
            if r.image in thesis.images:
                picture(par, r)
                continue
            if r.image:
                r = Run(_missing_picture(r), italic=True)
            run = par.add_run(_CONTROL.sub("", r.text))
            run.bold, run.italic = (bold or r.bold) or None, r.italic or None
            if r.code:
                run.font.name = "Consolas"
            # Word keeps separate bold and italic settings for complex scripts.
            run.font.cs_bold, run.font.cs_italic, run.font.rtl = run.bold, run.italic, rtl or None
        return par

    footer = doc.sections[0].footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for kind in ("begin", None, "end"):
        part = OxmlElement("w:fldChar" if kind else "w:instrText")
        if kind:
            part.set(qn("w:fldCharType"), kind)
        else:
            part.text = "PAGE"
        footer.add_run()._r.append(part)

    for text, style in ((thesis.title, "Title"), (thesis.author, None), (thesis.affiliation, None)):
        if text:
            doc.add_paragraph(_CONTROL.sub("", text), style=style).alignment = WD_ALIGN_PARAGRAPH.CENTER
    if thesis.abstract.strip():
        doc.add_page_break()
        doc.add_heading("Abstract", 1)
        doc.add_paragraph(_CONTROL.sub("", thesis.abstract))
    for section in thesis.sections:
        doc.add_page_break()
        doc.add_heading(_CONTROL.sub("", section.title), 1)
        for b in section.blocks:
            if b.kind == "heading":
                add(doc.add_heading("", min(b.level + 1, 9)), b.runs)
            elif b.kind == "table" and b.rows:
                table = doc.add_table(rows=0, cols=max(len(r) for r in b.rows), style="Table Grid")
                for i, row in enumerate(b.rows):
                    for cell, runs in zip(table.add_row().cells, row, strict=False):
                        add(cell.paragraphs[0], runs, bold=i == 0)
                doc.add_paragraph()
            elif b.kind == "rule":
                doc.add_paragraph("* * *").alignment = WD_ALIGN_PARAGRAPH.CENTER
            else:
                par = add(doc.add_paragraph(style="Quote" if b.kind == "quote" else None),
                          ([Run(f"{b.marker}\t")] if b.marker else []) + b.runs)
                if b.level:
                    par.paragraph_format.left_indent = Pt(24 * b.level)
                    par.paragraph_format.first_line_indent = Pt(-18) if b.marker else None
                    par.paragraph_format.tab_stops.add_tab_stop(Pt(24 * b.level))
    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def _fonts() -> None:
    """DejaVu, which matplotlib ships, covers Latin, Greek, Cyrillic and mathematical signs."""
    import matplotlib
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    if "NX" in pdfmetrics.getRegisteredFontNames():
        return
    folder = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    for name, file in (("NX-B", "DejaVuSerif-Bold"), ("NX-I", "DejaVuSerif-Italic"),
                       ("NX-BI", "DejaVuSerif-BoldItalic"), ("NX-M", "DejaVuSansMono"), ("NX", "DejaVuSerif")):
        pdfmetrics.registerFont(TTFont(name, str(folder / f"{file}.ttf")))
    pdfmetrics.registerFontFamily("NX", normal="NX", bold="NX-B", italic="NX-I", boldItalic="NX-BI")


def to_pdf(thesis: Thesis) -> bytes:
    """WeasyPrint shapes every script, including right to left. Where its system libraries are missing, a
    simpler writer handles Latin, Greek and Cyrillic text."""
    try:
        import weasyprint  # noqa: F401
    except (ImportError, OSError):
        return _simple_pdf(thesis)
    return _full_pdf(thesis)


def _all_text(thesis: Thesis) -> str:
    runs = [r for s in thesis.sections for b in s.blocks
            for r in [*b.runs, *(r for row in b.rows for cell in row for r in cell)]]
    return _CONTROL.sub("", "".join([thesis.title, thesis.author, thesis.affiliation, thesis.abstract,
                                     *(s.title for s in thesis.sections), *(r.text for r in runs)]))


def _refuse(missing: list[str]) -> None:
    if missing:
        raise AppError(422, "pdf_characters_unsupported",
                       "This server has no PDF font for some characters in this thesis. Export to Word instead, "
                       "and save as PDF from there.", {"characters": missing[:20]})


@lru_cache(maxsize=4096)
def _has_font(char: str) -> bool:
    found = subprocess.run(["fc-list", f":charset={ord(char):x}", "family"], capture_output=True, timeout=10)
    return bool(found.stdout.strip())


STYLE = """
@page { size: A4; margin: 2.5cm; @bottom-center { content: counter(page); font-size: 9pt } }
@page :first { @bottom-center { content: none } }
body { font: 11pt/1.55 "Noto Serif", "DejaVu Serif", serif }
h1, h2, h3, h4, h5, h6 { line-height: 1.3; break-after: avoid } h1 { font-size: 19pt; break-before: page }
.title { font-size: 22pt; font-weight: bold; margin-top: 6cm; line-height: 1.35 } .cover { text-align: center }
p { margin: 0 0 .7em; white-space: pre-wrap; overflow-wrap: anywhere }
img { max-width: 100%; max-height: 20cm; image-resolution: 150dpi }
table { border-collapse: collapse; width: 100%; font-size: 9pt; margin: 0 0 1em } thead { font-weight: bold }
td { border: .5pt solid #888; padding: 3pt 5pt; vertical-align: top; overflow-wrap: anywhere }
pre { background: #f3f4f6; padding: 6pt; font: 8pt/1.4 "DejaVu Sans Mono", monospace; white-space: pre-wrap }
code { font-family: "DejaVu Sans Mono", monospace; font-size: .85em } .quote { margin: 0 2em 1em }
.item { display: flex; gap: .6em } .item span { flex: none } .rule { text-align: center }
.toc a { color: inherit; text-decoration: none; display: block }
.toc a::after { content: leader(".") target-counter(attr(href), page) }
"""


def _full_pdf(thesis: Thesis) -> bytes:
    from weasyprint import HTML
    from weasyprint.urls import URLFetcher

    # One character per Unicode row of 256 is enough to notice a script without a font.
    rows = {ord(c) // 256: c for c in sorted(set(_all_text(thesis))) if unicodedata.category(c)[0] in "LN"}
    _refuse([c for c in rows.values() if not _has_font(c)])

    def text(value: str) -> str:
        return escape(_CONTROL.sub("", value), {'"': "&quot;"})

    def way(value: str | list[Run]) -> str:
        plain = value if isinstance(value, str) else "".join(r.text for r in value)
        return ' dir="rtl"' if _right_to_left(plain) else ' dir="ltr"'

    def html(runs: list[Run]) -> str:
        out = ""
        for r in runs:
            if r.image in thesis.images:
                data = thesis.images[r.image]
                kind = "png" if data.startswith(b"\x89PNG") else "jpeg"
                out += f'<img alt="{text(r.text)}" src="data:image/{kind};base64,{b64encode(data).decode()}">'
                continue
            t = f"<em>{text(_missing_picture(r))}</em>" if r.image else text(r.text)
            t = f"<code>{t}</code>" if r.code else t
            t = f"<strong>{t}</strong>" if r.bold else t
            out += f"<em>{t}</em>" if r.italic else t
        return out

    def block(b: Block) -> str:
        if b.kind == "heading":
            tag = f"h{min(b.level + 1, 6)}"
            return f'<{tag}{way(b.runs)}>{html(b.runs)}</{tag}>'
        if b.kind == "table":
            lines = ["<tr>" + "".join(f'<td{way(c)}>{html(c)}</td>' for c in row) + "</tr>" for row in b.rows]
            return f"<table><thead>{''.join(lines[:1])}</thead><tbody>{''.join(lines[1:])}</tbody></table>"
        if b.kind == "code":
            return f"<pre>{text(b.runs[0].text)}</pre>"
        if b.kind == "rule":
            return '<p class="rule">* * *</p>'
        side = "right" if "rtl" in way(b.runs) else "left"
        indent = b.level - 1 if b.marker else b.level
        style = f' style="margin-{side}: {1.5 * indent}em"' if indent > 0 else ""
        if b.marker:
            return f'<div class="item"{way(b.runs)}{style}><span>{b.marker}</span><p>{html(b.runs)}</p></div>'
        return f'<p{way(b.runs)} class="{b.kind}"{style}>{html(b.runs)}</p>'

    parts = [f'<div class="cover"><p class="title"{way(thesis.title)}>{text(thesis.title)}</p>'
             f'<p{way(thesis.author)}>{text(thesis.author)}</p><p>{text(thesis.affiliation)}</p></div>']
    if thesis.abstract.strip():
        parts.append(f'<h1>Abstract</h1><p{way(thesis.abstract)}>{text(thesis.abstract)}</p>')
    entries = "".join(f'<a{way(s.title)} href="#s{i}">{text(s.title)}</a>' for i, s in enumerate(thesis.sections))
    parts.append(f'<h1>Contents</h1><div class="toc">{entries}</div>')
    for i, s in enumerate(thesis.sections):
        parts.append(f'<h1 id="s{i}"{way(s.title)}>{text(s.title)}</h1>' + "".join(map(block, s.blocks)))
    page = (f'<html><head><meta name="author" content="{text(thesis.author)}"><title>{text(thesis.title)}</title>'
            f"<style>{STYLE}</style></head><body>{''.join(parts)}</body></html>")
    # Only embedded pictures may load: no files, no network.
    return HTML(string=page, url_fetcher=URLFetcher(allowed_protocols=["data"])).write_pdf()


def _simple_pdf(thesis: Thesis) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfbase import pdfmetrics
    from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    _fonts()
    glyphs = pdfmetrics.getFont("NX").face.charToGlyph
    _refuse(sorted({c for c in _all_text(thesis) if not c.isspace() and ord(c) not in glyphs}))

    base = ParagraphStyle("base", fontName="NX", fontSize=10.5, leading=16, spaceAfter=8)
    center = ParagraphStyle("center", parent=base, alignment=TA_CENTER)
    title = ParagraphStyle("title", parent=center, fontName="NX-B", fontSize=20, leading=28, spaceAfter=24)
    mono = ParagraphStyle("mono", parent=base, fontName="NX-M", fontSize=8, leading=11, backColor="#f3f4f6")

    def heading(level):
        size = {1: 18, 2: 14, 3: 12}.get(level, 11)
        return ParagraphStyle(f"h{level}", parent=base, fontName="NX-B", fontSize=size, leading=size * 1.4,
                              spaceBefore=12, keepWithNext=True)

    def markup(runs, bold=False):
        out = ""
        for r in runs:
            if r.image:
                if r.image in thesis.images:
                    continue
                r = Run(_missing_picture(r), italic=True)
            t = escape(_CONTROL.sub("", r.text)).replace("\n", "<br/>")
            t = f'<font name="NX-M">{t}</font>' if r.code else t
            t = f"<b>{t}</b>" if r.bold or bold else t
            out += f"<i>{t}</i>" if r.italic else t
        return out

    story = [Spacer(1, 6 * cm), Paragraph(escape(thesis.title), title), Paragraph(escape(thesis.author), center),
             Paragraph(escape(thesis.affiliation), center)]
    if thesis.abstract.strip():
        story += [PageBreak(), Paragraph("Abstract", heading(1)),
                  Paragraph(markup([Run(thesis.abstract)]), base)]
    width = A4[0] - 5 * cm
    for section in thesis.sections:
        story += [PageBreak(), Paragraph(escape(section.title), heading(1))]
        for b in section.blocks:
            if b.kind == "heading":
                story.append(Paragraph(markup(b.runs), heading(b.level + 1)))
            elif b.kind == "table" and b.rows:
                n = max(len(r) for r in b.rows)
                small = ParagraphStyle("cell", parent=base, fontSize=8.5, leading=11, spaceAfter=0)
                rows = [[Paragraph(markup(c, i == 0), small) for c in r] + [""] * (n - len(r))
                        for i, r in enumerate(b.rows)]
                story += [Table(rows, colWidths=[width / n] * n, repeatRows=1, splitInRow=1, style=TableStyle([
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")])),
                    Spacer(1, 10)]
            elif b.kind == "rule":
                story.append(Paragraph("* * *", center))
            elif b.kind == "code":
                code = escape(b.runs[0].text).replace(" ", "&nbsp;").replace("\n", "<br/>")
                story.append(Paragraph(code, mono))
            else:
                indent = 18 * b.level + (24 if b.kind == "quote" else 0)
                style = ParagraphStyle("p", parent=base, leftIndent=indent, bulletIndent=max(indent - 16, 0))
                story.append(Paragraph(markup(b.runs), style, bulletText=b.marker or None))
                for r in b.runs:
                    if r.image in thesis.images:
                        size = ImageReader(BytesIO(thesis.images[r.image])).getSize()
                        scale = min(0.48, width / size[0], 20 * cm / size[1])  # 150 dots an inch
                        story.append(Image(BytesIO(thesis.images[r.image]), size[0] * scale, size[1] * scale))

    def number(canvas, doc):
        canvas.setFont("NX", 9)
        canvas.drawCentredString(A4[0] / 2, 1.3 * cm, str(doc.page))

    out = BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=2.5 * cm, rightMargin=2.5 * cm, topMargin=2.5 * cm,
                      bottomMargin=2.5 * cm, title=thesis.title, author=thesis.author
                      ).build(story, onLaterPages=number)
    return out.getvalue()
