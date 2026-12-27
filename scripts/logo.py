"""Draws the logo files in assets/ and app/. Run it after changing the hamster. Needs Mona Sans installed."""
import math
import sys
from pathlib import Path

import cairo
import gi
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
YELLOW, INK, WHITE = "#FFD61F", "#1C1600", "#FFFFFF"


def hamster(body, cheeks, words=True):
    """200 x 200. Without the words in its cheeks for sizes under 40 px."""
    lines = "".join(f'<rect x="{x}" y="{y}" width="{w}" height="7" rx="3.5"/>'
                    for x in (36, 126) for y, w in ((112, 38), (124, 30), (136, 22))) if words else ""
    return (f'<g fill="{body}"><circle cx="63" cy="54" r="19"/><circle cx="137" cy="54" r="19"/>'
            '<path d="M100 36c40 0 58 26 60 52 20 8 28 24 26 42-3 26-26 35-50 35H64c-24 0-47-9-50-35-2-18 6-34 26-42 2-26 20-52 60-52z"/></g>'
            f'<g fill="{cheeks}"><ellipse cx="55" cy="126" rx="33" ry="29"/><ellipse cx="145" cy="126" rx="33" ry="29"/>'
            '<circle cx="79" cy="80" r="7"/><circle cx="121" cy="80" r="7"/><path d="M93 98h14q4 0 1 4l-5 6q-3 3-6 0l-5-6q-3-4 1-4z"/>'
            f'<path d="M92 128h7v16q-7 0-7-6zM101 128h7v10q0 6-7 6z"/></g><g fill="{body}">{lines}</g>')


def text(t, size, weight, spacing):
    """The text as a path, its width, and its baseline."""
    c = cairo.Context(cairo.RecordingSurface(cairo.CONTENT_COLOR_ALPHA, None))
    layout, font, attrs = PangoCairo.create_layout(c), Pango.FontDescription.from_string("Mona Sans"), Pango.AttrList()
    font.set_variations(f"wght={weight},wdth=125")
    font.set_absolute_size(size * Pango.SCALE)
    layout.set_font_description(font)
    attrs.insert(Pango.attr_letter_spacing_new(int(spacing * Pango.SCALE)))
    layout.set_attributes(attrs)
    layout.set_text(t, -1)
    PangoCairo.layout_path(c, layout)
    d = "".join("MLCZ"[kind] + " ".join(f"{p:.1f}" for p in points) for kind, points in c.copy_path())
    return d, c.path_extents()[2], layout.get_baseline() / Pango.SCALE


def svg(w, h, inner):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" viewBox="0 0 {w:.0f} {h:.0f}">{inner}</svg>\n'


def main():
    if "Mona Sans" not in {f.get_name() for f in PangoCairo.FontMap.get_default().list_families()}:
        sys.exit("Install fonts/MonaSans.ttf first")
    tile = f'<rect width="200" height="200" rx="44" fill="{YELLOW}"/>'
    icon = svg(200, 200, tile + hamster(INK, WHITE))
    for f in ("app/icon.svg", "assets/icon.svg"):
        (ROOT / f).write_text(icon)
    (ROOT / "assets/icon-small.svg").write_text(svg(200, 200, tile + hamster(INK, WHITE, words=False)))
    name, width, base = text("Wordkeep", 60, 780, -2.4)
    for look, body, cheeks in (("light", INK, WHITE), ("dark", WHITE, "#0E1012")):
        inner = f'<g transform="scale(.44)">{hamster(body, cheeks)}</g><path fill="{body}" transform="translate(94 {63 - base:.1f})" d="{name}"/>'
        (ROOT / f"assets/logo-{look}.svg").write_text(svg(math.ceil(94 + width + 4), 88, inner))
    big, _w, base = text("Wordkeep", 116, 780, -4.8)
    line, _w, line_base = text("Dictation that keeps your words.", 29, 600, -.4)
    (ROOT / "assets/banner.svg").write_text(svg(1280, 360, f'<rect width="1280" height="360" rx="36" fill="{YELLOW}"/>'
        f'<path fill="{INK}" transform="translate(64 {186 - base:.1f})" d="{big}"/><path fill="{INK}" transform="translate(70 {246 - line_base:.1f})" d="{line}"/>'
        f'<g transform="translate(846 -14) scale(1.94)">{hamster(INK, WHITE)}</g>'))


if __name__ == "__main__":
    main()
