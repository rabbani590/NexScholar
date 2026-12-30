"""Writes the logo SVG files in public/brand with the lettering as outlines.

Usage: pip install fonttools brotli; npm i --no-save @fontsource/manrope; python scripts/build-brand.py
Then run `node scripts/build-brand-png.mjs` for the PNG files.
"""
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "public" / "brand"
FONTS = ROOT / "node_modules" / "@fontsource" / "manrope" / "files"
MIDNIGHT, WHITE, GOLD, SLATE, PALE = "#101d35", "#ffffff", "#e6c77a", "#5d6c82", "#b6c2d9"


def outline(text, weight, size, x, y, tracking=0.0):
    font = TTFont(FONTS / f"manrope-latin-{weight}-normal.woff2")
    glyphs, cmap = font.getGlyphSet(), font.getBestCmap()
    scale = size / font["head"].unitsPerEm
    pen = SVGPathPen(glyphs, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
    for char in text:
        glyph = glyphs[cmap[ord(char)]]
        glyph.draw(TransformPen(pen, (scale, 0, 0, -scale, x, y)))
        x += glyph.width * scale + tracking
    return pen.getCommands(), x


def mark(colour, transform=""):
    return (
        f'<g{transform}><path d="M8 25V9l15 16V9.5" fill="none" stroke="{colour}" stroke-width="3" '
        f'stroke-linecap="round" stroke-linejoin="round"/><g fill="{colour}"><circle cx="8" cy="25" r="3.5"/>'
        f'<circle cx="8" cy="9" r="3.5"/><circle cx="23" cy="25" r="3.5"/></g><circle cx="25" cy="6.5" r="4.5" fill="{GOLD}"/></g>'
    )


def svg(name, width, height, body, title="NexScholar"):
    (OUT / name).write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:g} {height:g}" role="img"><title>{title}</title>{body}</svg>\n'
    )


OUT.mkdir(parents=True, exist_ok=True)
for theme, ink, soft in (("light", MIDNIGHT, SLATE), ("dark", WHITE, PALE)):
    word, end = outline("NexScholar", 700, 22, 38, 24, -0.3)
    svg(f"logo-horizontal-on-{theme}.svg", round(end + 2), 32, mark(ink) + f'<path d="{word}" fill="{ink}"/>')
    word, end = outline("NexScholar", 700, 22, 46, 20, -0.3)
    line, end2 = outline("Research Beyond Limits.", 500, 9.6, 46.5, 34)
    svg(
        f"logo-tagline-on-{theme}.svg", round(max(end, end2) + 2), 40,
        mark(ink, ' transform="translate(0 2) scale(1.12)"') + f'<path d="{word}" fill="{ink}"/><path d="{line}" fill="{soft}"/>',
        "NexScholar. Research Beyond Limits.",
    )
    svg(f"icon-on-{theme}.svg", 32, 32, mark(ink))

tile = mark(WHITE, ' transform="translate(4.2 4.2) scale(.74)"')
svg("app-icon.svg", 32, 32, f'<rect width="32" height="32" rx="7" fill="{MIDNIGHT}"/>{tile}')
# Full bleed: phones cut their own corner shape.
svg("app-icon-square.svg", 32, 32, f'<rect width="32" height="32" fill="{MIDNIGHT}"/>' + mark(WHITE, ' transform="translate(6.6 6.6) scale(.59)"'))
word, end = outline("NexScholar", 700, 92, 0, 0, -1.3)
line, end2 = outline("Research Beyond Limits.", 500, 40, 0, 0)
svg(
    "social-card.svg", 1200, 630,
    f'<rect width="1200" height="630" fill="{MIDNIGHT}"/>{mark(WHITE, " transform=" + chr(34) + "translate(90 230) scale(5)" + chr(34))}'
    f'<path transform="translate(300 322)" d="{word}" fill="{WHITE}"/><path transform="translate(304 390)" d="{line}" fill="{PALE}"/>',
    "NexScholar. Research Beyond Limits.",
)
(ROOT / "app" / "icon.svg").write_text((OUT / "app-icon.svg").read_text())
