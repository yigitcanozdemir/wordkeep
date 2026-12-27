"""Draws the logo files and the README's pictures in assets/ and app/. Needs Mona Sans installed."""
import math
import sys
from pathlib import Path

import cairo
import gi
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from draw import ICONS  # noqa: E402

# The pictures of each README: file ending, slogan, the sentence on its way, the message in the demo, "Writing", the space key.
SAID = {
    "": ("Dictation that keeps your words.",
         (("You say", "So ~um I asked ~cloud_code to fix ~the the tests"), ("A small model suggests", "So I ~requested +Claude_Code to fix the tests."),
          ("You get", "So I asked Claude Code to fix the tests.")),
         (("To", "Sam"), ("Subject", "Tests")), "Writing", "Space"),
    ".tr": ("Sen nasıl söylediysen öyle yazar.",
            (("Sen söylersin", "~eee testleri ~klod_kod düzeltsin dedim"), ("Küçük bir model önerir", "Testleri +Claude_Code ~onarsın dedim."),
             ("Sonuç", "Testleri Claude Code düzeltsin dedim.")),
            (("Kime", "Deniz"), ("Konu", "Testler")), "Yazıyor", "Boşluk"),
}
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


def text(t, size, weight, spacing, width=125):
    """The text as a path, its width, and its baseline."""
    c = cairo.Context(cairo.RecordingSurface(cairo.CONTENT_COLOR_ALPHA, None))
    layout, font, attrs = PangoCairo.create_layout(c), Pango.FontDescription.from_string("Mona Sans"), Pango.AttrList()
    font.set_variations(f"wght={weight},wdth={width}")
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


def how(ink, soft, rows):
    """One sentence on its way: what was said, what the model wants, what is kept. "~" marks a word that goes, "+" a new one, "_" a space.
    The words are what cleanup.py really does with this sentence."""
    out = [f'<path d="M40 74V300" stroke="{soft}" stroke-width="3" stroke-dasharray="1 10" stroke-linecap="round"/>']
    for i, (icon, (title, words)) in enumerate(zip(("mic", "chip", "check"), rows)):
        y, last = 14 + i * 124, i == 2
        color = INK if last else ink
        if last:
            out.append(f'<rect y="{y - 14}" width="880" height="116" rx="22" fill="{YELLOW}"/>')
        out.append(f'<rect x="12" y="{y + 16}" width="56" height="56" rx="15" fill="{INK if last else soft}"/>'
                   f'<path transform="translate(24 {y + 28}) scale(1.34)" d="{ICONS[icon]}" fill="none" stroke="{YELLOW if last else ink}" '
                   'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>')
        d, _w, base = text(title, 20, 560, 0, 100)
        out.append(f'<path transform="translate(92 {y + 26 - base:.1f})" d="{d}" fill="{color}" opacity=".7"/>')
        x = 92
        for word in words.split():
            mark = word[0] if word[0] in "~+" else ""
            d, w, base = text(word.lstrip("~+").replace("_", " "), 29, 660 if last or mark == "+" else 540, -.3, 104)
            if mark == "+":
                out.append(f'<rect x="{x - 4}" y="{y + 38}" width="{w + 9:.1f}" height="40" fill="{YELLOW}"/>')
            out.append(f'<path transform="translate({x:.1f} {y + 68 - base:.1f})" d="{d}" fill="{INK if mark == "+" else color}"'
                       + (' opacity=".5"/>' if mark == "~" else "/>"))
            if mark == "~":
                out.append(f'<path d="M{x - 2:.1f} {y + 60}h{w + 5:.1f}" stroke="{color}" stroke-width="2.600"/>')
            x += w + 10
    return svg(880, 364, "".join(out))


def demo(scene, paper, ink, soft, sentence, lines, writing, space):
    """Nine seconds in a loop: press the keys, talk, and the words land in the message. The bar is the one from overlay/.
    Whoever asks for less motion sees the bar listening."""
    def put(t, x, y, size, weight, fill, wide=104, extra=""):
        d, w, base = text(t, size, weight, -.2, wide)
        return f'<path transform="translate({x:.1f} {y - base:.1f})" d="{d}" fill="{fill}" {extra}/>', w

    def span(name, start, end, fade=.12):
        """Visible from start to end, in seconds of the loop."""
        a, b, f = start / 9 * 100, end / 9 * 100, fade / 9 * 100
        return (f"@keyframes {name}{{0%,{max(0, a - f):.2f}%{{opacity:0}}{a:.2f}%,{b:.2f}%{{opacity:1}}{b + f:.2f}%,100%{{opacity:0}}}}"
                f".{name}{{animation:{name} 9s linear infinite}}")

    css = ["".join((span("bar", .7, 6), span("live", .7, 4.6, .01), span("write", 4.6, 6, .01), span("words", 6, 8.7), span("press", .4, .75, .05),
                    span("again", 4.4, 4.75, .05)))]
    out = [f'<rect width="880" height="430" rx="26" fill="{scene}"/><rect x="90" y="40" width="700" height="334" rx="18" fill="{paper}"/>']
    for y, (name, value) in zip((88, 140), lines):
        out += [put(name, 122, y, 18, 520, ink, 100, 'opacity=".55"')[0], put(value, 214, y, 18, 620, ink, 100)[0],
                f'<rect x="122" y="{y + 18}" width="636" height="1.500" fill="{soft}"/>']
    said, width = put(sentence, 122, 212, 25, 560, ink)
    out.append(f'<g class="words off">{said}<rect x="{124 + width:.0f}" y="190" width="2.500" height="28" fill="{ink}"/></g>')
    x = 122
    for key in ("Ctrl", space):
        cap, w = put(key, x + 14, 314, 17, 620, ink, 100)
        out.append(f'<rect x="{x}" y="290" width="{w + 28:.0f}" height="36" rx="9" fill="{soft}"/>'
                   + "".join(f'<rect class="{c} off" x="{x}" y="290" width="{w + 28:.0f}" height="36" rx="9" fill="{YELLOW}"/>' for c in ("press", "again")) + cap)
        x += w + 36
    bar = ['<rect width="348" height="60" rx="19" fill="#0E1012" stroke="#FFFFFF" stroke-opacity=".12"/>'
           '<path d="M25 25l10 10M35 25l-10 10" stroke="#FFFFFF" stroke-opacity=".66" stroke-width="2" stroke-linecap="round"/>'
           '<rect x="58" y="8" width="232" height="44" rx="12" fill="#1E46FF"/><rect x="296" y="8" width="44" height="44" rx="12" fill="#FFFFFF"/>'
           '<rect x="311" y="23" width="14" height="14" rx="3" fill="#0E1012"/>']
    for s in range(4):
        css.append(span(f"s{s}", .7 + s if s else .5, 1.69 + s if s < 3 else 4.6, .01))
        bar.append(put(f"0:0{s}", 74, 37, 19, 700, "#FFFFFF", 100, f'class="s{s}{"" if s == 2 else " off"}"')[0])
    for i in range(18):
        h = 7 + 25 * abs(math.sin(i * 1.9) * math.cos(i * .55))
        bar.append(f'<rect class="v" style="animation-duration:{.62 + i * 37 % 50 / 100:.2f}s" x="{134 + i * 8}" y="{30 - h / 2:.1f}" width="4" height="{h:.1f}" rx="2" fill="#FFFFFF"/>')
    busy, _w = put(writing, 74, 36, 17, 700, "#1D1147", 100)
    out.append(f'<g class="bar"><g transform="translate(266 346)">{"".join(bar)}<g class="write off"><rect x="58" y="8" width="282" height="44" rx="12" fill="#C9BBFF"/>{busy}</g></g></g>')
    css.append("@keyframes v{from{transform:scaleY(.3)}to{transform:scaleY(1.150)}}.v{animation:v .8s ease-in-out infinite alternate;transform-box:fill-box;transform-origin:center}")
    return svg(880, 430, f'<style>.off{{opacity:0}}@media (prefers-reduced-motion:no-preference){{{"".join(css)}}}</style>' + "".join(out))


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
    for look, ink, soft in (("light", INK, "#E9EBEE"), ("dark", WHITE, "#2A2F36")):
        for end, (_slogan, rows, *_rest) in SAID.items():
            (ROOT / f"assets/how-{look}{end}.svg").write_text(how(ink, soft, rows))
    for look, colors in (("light", ("#E9EBEE", WHITE, INK, "#E9EBEE")), ("dark", ("#1B2027", "#0E1012", WHITE, "#2A2F36"))):
        for end, (_slogan, rows, lines, writing, space) in SAID.items():
            (ROOT / f"assets/demo-{look}{end}.svg").write_text(demo(*colors, rows[-1][1], lines, writing, space))
    big, _w, base = text("Wordkeep", 116, 780, -4.8)
    for end, (slogan, *_rest) in SAID.items():
        line, _w, line_base = text(slogan, 29, 600, -.4)
        (ROOT / f"assets/banner{end}.svg").write_text(svg(1280, 360, f'<rect width="1280" height="360" rx="36" fill="{YELLOW}"/>'
            f'<path fill="{INK}" transform="translate(64 {186 - base:.1f})" d="{big}"/><path fill="{INK}" transform="translate(70 {246 - line_base:.1f})" d="{line}"/>'
            f'<g transform="translate(846 -14) scale(1.94)">{hamster(INK, WHITE)}</g>'))


if __name__ == "__main__":
    main()
