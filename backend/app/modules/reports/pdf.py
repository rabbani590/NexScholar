"""Markdown to PDF. Runs inside the limited engine process, so it imports nothing of the application.

Letters that the fonts lack are refused with a clear message instead of being printed as empty boxes.
"""

from __future__ import annotations

import re
from html import escape
from pathlib import Path

NAVY, GREY, LINE, SHADE = "#14233f", "#5b6472", "#c9d0da", "#f3f5f9"
_CJK = re.compile(r"[\u2e80-\u30ff\u3400-\u9fff\uf900-\ufaff\uff00-\uffef]+")


def _fonts():
    from matplotlib import get_data_path
    from reportlab.lib.fonts import addMapping
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.pdfbase.ttfonts import TTFont

    folder = Path(get_data_path()) / "fonts" / "ttf"
    for i, (name, file) in enumerate(
        [
            ("NX", "DejaVuSerif"),
            ("NX-B", "DejaVuSerif-Bold"),
            ("NX-I", "DejaVuSerif-Italic"),
            ("NX-BI", "DejaVuSerif-BoldItalic"),
        ]
    ):
        pdfmetrics.registerFont(TTFont(name, str(folder / f"{file}.ttf")))
        addMapping("NX", i % 2, i // 2, name)
    for name, file in (("NXS", "DejaVuSans"), ("NXS-B", "DejaVuSans-Bold"), ("NXM", "DejaVuSansMono")):
        pdfmetrics.registerFont(TTFont(name, str(folder / f"{file}.ttf")))
    (
        addMapping("NXS", 0, 0, "NXS"),
        addMapping("NXS", 1, 0, "NXS-B"),
        addMapping("NXS", 0, 1, "NXS"),
        addMapping("NXS", 1, 1, "NXS-B"),
    )
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    return set(pdfmetrics.getFont("NX").face.charToGlyph) & set(pdfmetrics.getFont("NXS").face.charToGlyph)


def _missing(text: str, have: set) -> list[str]:
    return sorted(
        {
            c
            for c in _CJK.sub("", text)
            if ord(c) not in have and not c.isspace() and c not in "\u200b\ufeff\u00ad"
        }
    )


def _text(s: str) -> str:
    return _CJK.sub(lambda m: f'<font name="STSong-Light">{m[0]}</font>', escape(s, quote=False))


def _inline(token) -> str:
    out = []
    for t in token.children or []:
        if t.type == "text":
            out.append(_text(t.content))
        elif t.type == "code_inline":
            out.append(f'<font name="NXM" size="8.5">{_text(t.content)}</font>')
        elif t.type in ("strong_open", "strong_close", "em_open", "em_close"):
            out.append(
                {"strong_open": "<b>", "strong_close": "</b>", "em_open": "<i>", "em_close": "</i>"}[t.type]
            )
        elif t.type == "softbreak":
            out.append(" ")
        elif t.type == "hardbreak":
            out.append("<br/>")
        elif t.type == "link_open" and re.match(r"https?://", str(t.attrs.get("href"))):
            out.append(f'<link href="{escape(str(t.attrs["href"]))}" color="{NAVY}">')
        elif t.type == "link_close":
            out.append("</link>")
        elif t.type == "image":
            out.append(_text(t.content))
    text = "".join(out)
    return text if text.count("<link ") == text.count("</link>") else text.replace("</link>", "")


def render(markdown: str, title: str, out, images) -> None:
    from markdown_it import MarkdownIt
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.platypus import (
        BaseDocTemplate,
        Frame,
        HRFlowable,
        Image,
        NextPageTemplate,
        PageBreak,
        PageTemplate,
        Paragraph,
        Preformatted,
        Spacer,
        Table,
        TableStyle,
    )

    markdown = markdown.replace("\u00ad", "").replace("\u200b", "").replace("\ufeff", "")
    if bad := _missing(markdown + title, _fonts()):
        raise ValueError(
            "The PDF fonts have no letters for "
            + " ".join(bad[:12])
            + ". Download the Word version, which uses the fonts of your computer."
        )
    base = ParagraphStyle(
        "body", fontName="NX", fontSize=10, leading=15, spaceAfter=7, alignment=TA_LEFT, textColor="#1c1f26"
    )
    style = {
        "p": base,
        "h1": ParagraphStyle(
            "h1", base, fontName="NXS-B", fontSize=19, leading=25, spaceAfter=12, textColor=NAVY
        ),
        "h2": ParagraphStyle(
            "h2",
            base,
            fontName="NXS-B",
            fontSize=14,
            leading=19,
            spaceBefore=12,
            spaceAfter=6,
            textColor=NAVY,
            keepWithNext=1,
        ),
        "h3": ParagraphStyle(
            "h3",
            base,
            fontName="NXS-B",
            fontSize=11.5,
            leading=16,
            spaceBefore=8,
            spaceAfter=4,
            textColor=NAVY,
            keepWithNext=1,
        ),
        "quote": ParagraphStyle("quote", base, leftIndent=12, textColor=GREY, borderPadding=(2, 0, 2, 8)),
        "li": ParagraphStyle("li", base, leftIndent=16, bulletIndent=4, spaceAfter=3),
        "code": ParagraphStyle(
            "code", base, fontName="NXM", fontSize=8, leading=11, backColor=SHADE, borderPadding=4
        ),
    }
    page, wide = A4, landscape(A4)
    margin = 22 * mm

    def furniture(canvas, doc):
        w, _ = canvas._pagesize
        canvas.setFont("NXS", 7.5)
        canvas.setFillColor(GREY)
        canvas.drawRightString(w - margin, 12 * mm, f"{doc.page}")
        if not _CJK.search(title):
            canvas.drawString(margin, 12 * mm, title if len(title) <= 90 else title[:87] + "...")

    doc = BaseDocTemplate(
        str(out),
        pagesize=page,
        title=title,
        author="",
        creator="NexScholar",
        producer="NexScholar",
        leftMargin=margin,
        rightMargin=margin,
        topMargin=margin,
        bottomMargin=margin,
    )
    box = lambda s: Frame(margin, margin, s[0] - 2 * margin, s[1] - 2 * margin, 0, 0, 0, 0)  # noqa: E731
    doc.addPageTemplates(
        [
            PageTemplate("tall", [box(page)], onPage=furniture, pagesize=page),
            PageTemplate("wide", [box(wide)], onPage=furniture, pagesize=wide),
        ]
    )
    width = page[0] - 2 * margin
    flow, tokens, i = [], MarkdownIt("commonmark", {"html": False}).enable("table").parse(markdown), 0
    lists, quote, first = [], 0, False
    images = Path(images).resolve()

    def table(rows):
        n = len(rows[0])
        landscape_page = n > 7
        room = wide[0] - 2 * margin if landscape_page else width
        size = 8 if n <= 5 else 7 if n <= 9 else 6
        cell = ParagraphStyle(
            "cell", base, fontName="NXS", fontSize=size, leading=size * 1.35, spaceAfter=0, splitLongWords=1
        )
        head = ParagraphStyle("head", cell, fontName="NXS-B", textColor="#ffffff")
        plain = lambda s: re.sub(r"<[^>]+>", "", s)  # noqa: E731
        need = [
            min(
                60,
                max(
                    5,
                    max(len(plain(r[c])) for r in rows),
                    max((len(w) for w in plain(rows[0][c]).split()), default=0) * 1.3,
                ),
            )
            for c in range(n)
        ]
        # no column is narrower than the longest word of its heading, as long as the page has the room
        low = [
            8 + max((stringWidth(w, "NXS-B", size) for w in plain(rows[0][c]).split()), default=0)
            for c in range(n)
        ]
        low = low if sum(low) < room else [0] * n
        cols = [w + (room - sum(low)) * x / sum(need) for w, x in zip(low, need, strict=True)]
        limit = 1200  # a cell taller than a page cannot be split
        data = [
            [
                Paragraph(
                    v if len(v) <= limit else _text(_plain(v)[:limit]) + " [...]", head if k == 0 else cell
                )
                for v in r
            ]
            for k, r in enumerate(rows)
        ]
        t = Table(data, colWidths=cols, repeatRows=1)
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor(LINE)),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(SHADE)]),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]
            )
        )
        flow.extend(
            [NextPageTemplate("wide"), PageBreak(), t, NextPageTemplate("tall"), PageBreak()]
            if landscape_page
            else [t, Spacer(1, 10)]
        )

    while i < len(tokens):
        t = tokens[i]
        if t.type == "heading_open":
            flow.append(Paragraph(_inline(tokens[i + 1]), style["h" + str(min(3, int(t.tag[1])))]))
            i += 2
        elif t.type in ("bullet_list_open", "ordered_list_open"):
            lists.append(None if t.type[0] == "b" else int(t.attrs.get("start", 1)))
        elif t.type in ("bullet_list_close", "ordered_list_close"):
            lists.pop()
            flow.append(Spacer(1, 4))
        elif t.type == "list_item_open":
            first = True
        elif t.type in ("blockquote_open", "blockquote_close"):
            quote += 1 if t.type.endswith("open") else -1
        elif t.type == "inline":
            pics = [c for c in t.children or [] if c.type == "image"]
            if pics and len([c for c in t.children if c.type != "softbreak"]) == len(pics):
                for c in pics:
                    from urllib.parse import unquote

                    p = (images / unquote(str(c.attrs["src"]))).resolve()
                    if images in p.parents and p.is_file():  # only files that came with this job
                        w, h = ImageReader(str(p)).getSize()
                        k = min(width / w, 150 * mm / h)
                        flow.append(Image(str(p), w * k, h * k))
            elif lists:
                bullet = "•" if lists[-1] is None else f"{lists[-1]}."
                flow.append(
                    Paragraph(
                        _inline(t),
                        ParagraphStyle(
                            "li", style["li"], leftIndent=16 * len(lists), bulletIndent=16 * len(lists) - 12
                        ),
                        bulletText=bullet if first else None,
                    )
                )
                if first and lists[-1] is not None:
                    lists[-1] += 1
                first = False
            else:
                flow.append(Paragraph(_inline(t), style["quote" if quote else "p"]))
        elif t.type == "table_open":
            rows = []
            while tokens[i].type != "table_close":
                if tokens[i].type == "tr_open":
                    rows.append([])
                elif tokens[i].type == "inline":
                    rows[-1].append(_inline(tokens[i]))
                i += 1
            table(rows)
        elif t.type in ("fence", "code_block"):
            for part in range(
                0,
                len(
                    lines := [
                        x[k : k + 95]
                        for x in t.content.rstrip().split("\n")
                        for k in range(0, max(len(x), 1), 95)
                    ]
                ),
                60,
            ):
                flow.append(Preformatted("\n".join(lines[part : part + 60]), style["code"]))
            flow.append(Spacer(1, 8))
        elif t.type == "hr":
            flow.append(HRFlowable(width="100%", color=LINE, spaceBefore=6, spaceAfter=10))
        i += 1
    doc.build(flow or [Paragraph("", base)])


def _plain(s: str) -> str:
    from html import unescape

    return unescape(re.sub(r"<[^>]+>", "", s))
