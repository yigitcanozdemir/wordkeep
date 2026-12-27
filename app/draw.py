"""Drawn parts: line icons, the live voice, and the small strip of a day."""
import math

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Graphene, Gsk, Gtk, Pango  # noqa: E402

from logos import LOGOS  # noqa: E402

ICONS = {  # 24 x 24, one stroke; "f:" parts are filled
    "history": "M4 6.500h16M4 12h16M4 17.500h9",
    "names": "M4.500 5.500a2 2 0 0 1 2-2h13v17h-13a2 2 0 0 1-2-2zM4.500 18.500a2 2 0 0 1 2-2h13M9 8h6",
    "settings": "M4 7.500h9M19 7.500h1M4 16.500h1M11 16.500h9M13 7.500a3 3 0 1 0 6 0a3 3 0 1 0-6 0M5 16.500a3 3 0 1 0 6 0a3 3 0 1 0-6 0",
    "models": "M12 3.5l7.500 4.200v8.600L12 20.500l-7.500-4.200V7.700zM4.800 7.900L12 12l7.200-4.100M12 12v8.300",
    "chip": "M7 5.500h10a1.500 1.500 0 0 1 1.500 1.500v10a1.500 1.500 0 0 1-1.500 1.500H7A1.500 1.500 0 0 1 5.500 17V7A1.500 1.500 0 0 1 7 5.500zM10 10h4v4h-4zM9 5.500V3M15 5.500V3M9 21v-2.500M15 21v-2.500M5.500 9H3M5.500 15H3M21 9h-2.500M21 15h-2.500",
    "globe": "M3.500 12a8.500 8.500 0 1 0 17 0a8.500 8.500 0 1 0-17 0M3.500 12h17M12 3.500c2.600 2.400 3.600 5.300 3.600 8.500s-1 6.100-3.600 8.500c-2.600-2.400-3.600-5.300-3.600-8.500s1-6.100 3.600-8.500z",
    "broom": "M19.500 3.500L13 10M10.500 8.500l5 5M9.500 9.500c-1 3-3 4.500-6 5l6 6c2.500-1 4.500-3 5-6zM7 17.500l2-2",
    "download": "M12 4v11M7.500 10.800L12 15.300l4.500-4.500M4.500 19.500h15",
    "key": "M4 16a4 4 0 1 0 8 0a4 4 0 1 0-8 0M11 13.200l8.500-8.700M16 8l3 3M13.500 10.500l2 2",
    "server": "M5.500 4h13A1.500 1.500 0 0 1 20 5.500v4a1.500 1.500 0 0 1-1.500 1.500h-13A1.500 1.500 0 0 1 4 9.500v-4A1.500 1.500 0 0 1 5.500 4zM5.500 13h13a1.500 1.500 0 0 1 1.500 1.500v4a1.500 1.500 0 0 1-1.500 1.500h-13A1.500 1.500 0 0 1 4 18.500v-4A1.500 1.500 0 0 1 5.500 13zM7.500 7.500h.01M7.500 16.500h.01M11 7.500h5M11 16.500h5",
    "info": "M3.500 12a8.500 8.500 0 1 0 17 0a8.500 8.500 0 1 0-17 0M12 11v5M12 8h.01",
    "disk": "M4 13.500l2.500-8h11l2.500 8v4a1.500 1.500 0 0 1-1.500 1.500h-13A1.500 1.500 0 0 1 4 17.500zM4 13.500h16M16.500 16.300h.01",
    "clock": "M3.500 12a8.500 8.500 0 1 0 17 0a8.500 8.500 0 1 0-17 0M12 7v5l3.500 2",
    "keyboard": "M4.500 6.500h15A1.500 1.500 0 0 1 21 8v8.500a1.500 1.500 0 0 1-1.500 1.500h-15A1.500 1.500 0 0 1 3 16.500V8a1.500 1.500 0 0 1 1.500-1.500zM7 10h.01M10.300 10h.01M13.700 10h.01M17 10h.01M8 14.500h8",
    "bar": "M4 5h16v9H4zM8 18.500h8M9 9.500h.01M12 8v3M15 9.500h.01",
    "clipboard": "M8.500 5H6.500A1.500 1.500 0 0 0 5 6.500v12A1.500 1.500 0 0 0 6.500 20h11a1.500 1.500 0 0 0 1.500-1.500v-12A1.500 1.500 0 0 0 17.500 5h-2M9 3.500h6v3.500H9zM9 12h6M9 15.500h4",
    "calendar": "M5.500 5.500h13A1.500 1.500 0 0 1 20 7v11.500a1.500 1.500 0 0 1-1.500 1.500h-13A1.500 1.500 0 0 1 4 18.500V7a1.500 1.500 0 0 1 1.500-1.500zM4 10h16M8 3.500v4M16 3.500v4",
    "look": "M3.500 12a8.500 8.500 0 1 0 17 0a8.500 8.500 0 1 0-17 0M12 3.500v17M12 7l6-1M12 11h8M12 15h7.500M12 19h4",
    "power": "M12 3.500v8M7 6.500a8 8 0 1 0 10 0",
    "refresh": "M19.500 12a7.500 7.500 0 1 1-2.200-5.300L19.500 9M19.500 4.500V9H15",
    "keep": "M5.500 4h13v16l-6.500-4.500L5.500 20z",
    "bolt": "M13 3.500L6 13.500h5.500L11 20.500l7-10h-5.500z",
    "bug": "M8 10.500a4 4 0 0 1 8 0v4.500a4 4 0 0 1-8 0zM12 11v8M9 7.500a3 3 0 0 1 6 0M8 13H4M20 13h-4M8.500 10L5 7.500M15.500 10L19 7.500M8.500 16.500L5 19M15.500 16.500L19 19",
    "bulb": "M9 16.500c0-2-2.800-3-2.800-6.500a5.800 5.800 0 0 1 11.600 0c0 3.500-2.800 4.500-2.800 6.500zM9.500 20h5",
    "code": "M8.500 7.500L4 12l4.500 4.500M15.500 7.500L20 12l-4.500 4.500M13.500 5l-3 14",
    "ring": "M4 12a8 8 0 1 0 16 0a8 8 0 1 0-16 0",
    "mic": "M12 3.500a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0v-5a3 3 0 0 1 3-3zM5.500 11.500a6.500 6.500 0 0 0 13 0M12 18v3",
    "stop": "f:M7 5h10a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z",
    "copy": "M9 8.500h9a1.500 1.500 0 0 1 1.500 1.500v9a1.500 1.500 0 0 1-1.500 1.500H9A1.500 1.500 0 0 1 7.500 19v-9A1.500 1.500 0 0 1 9 8.500zM4.500 15V5A1.500 1.500 0 0 1 6 3.500h9",
    "teach": "M4 20l1-4.500L16 4.500a2.100 2.100 0 0 1 3.500 3.500L8.500 19zM14 6.500l3.500 3.500",
    "bin": "M4.500 6.500h15M9 6.500V4h6v2.500M6.500 6.500l1 13.500h9l1-13.500M10.200 10.500v6M13.800 10.500v6",
    "close": "M6 6l12 12M18 6L6 18",
    "check": "M5 12.500l4.500 4.500L19 7.500",
}


def rgba(text, alpha=None):
    c = Gdk.RGBA()
    c.parse(text)
    if alpha is not None:
        c.alpha = alpha
    return c


def bar(snapshot, x, y, w, h, color):
    r = Gsk.RoundedRect()
    r.init_from_rect(Graphene.Rect().init(x, y, w, h), min(w, h) / 2)
    snapshot.push_rounded_clip(r)
    snapshot.append_color(color, r.bounds)
    snapshot.pop()


class Icon(Gtk.Widget):
    __gtype_name__ = "VxIcon"

    def __init__(self, name, size=22):
        super().__init__(width_request=size, height_request=size, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        self.size = size
        self.set(name)

    def set(self, name):
        d = ICONS[name]
        self.filled = d.startswith("f:")
        self.path = Gsk.Path.parse(d.removeprefix("f:"))
        self.queue_draw()

    def do_snapshot(self, s):
        k = self.size / 24
        s.translate(Graphene.Point().init((self.get_width() - self.size) / 2, (self.get_height() - self.size) / 2))
        s.scale(k, k)
        if self.filled:
            s.append_fill(self.path, Gsk.FillRule.WINDING, self.get_color())
            return
        stroke = Gsk.Stroke.new(1.8)
        stroke.set_line_cap(Gsk.LineCap.ROUND)
        stroke.set_line_join(Gsk.LineJoin.ROUND)
        s.append_stroke(self.path, stroke, self.get_color())


class Logo(Gtk.Widget):
    """A company's mark in the colour of the text, or the first letter of its name."""
    __gtype_name__ = "VxLogo"

    def __init__(self, name, letter="", size=24):
        super().__init__(width_request=size, height_request=size, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        self.size, self.letter = size, letter
        self.path = Gsk.Path.parse(LOGOS[name]) if name in LOGOS else None

    def do_snapshot(self, s):
        s.translate(Graphene.Point().init((self.get_width() - self.size) / 2, (self.get_height() - self.size) / 2))
        if self.path:
            s.scale(self.size / 24, self.size / 24)
            s.append_fill(self.path, Gsk.FillRule.EVEN_ODD, self.get_color())
            return
        write(self, s, self.letter[:1].upper(), self.size * .95, self.size / 2, self.size / 2, self.get_color())


def write(widget, s, text, size, cx, cy, color, weight=780):
    """Text centred on a point, for lettering inside a drawing."""
    layout = widget.create_pango_layout(text)
    font = Pango.FontDescription.from_string("Mona Sans")
    font.set_variations(f"wght={weight},wdth=112")
    font.set_absolute_size(size * Pango.SCALE)
    layout.set_font_description(font)
    w, h = layout.get_pixel_size()
    s.save()
    s.translate(Graphene.Point().init(cx - w / 2, cy - h / 2))
    s.append_layout(layout, color)
    s.restore()
    return w


def circle(x, y, r):
    b = Gsk.PathBuilder()
    b.add_circle(Graphene.Point().init(x, y), r)
    return b.to_path()


def card_name(gpu):
    """The name in three lines that fit between the fans: ('RTX', '4090', 'Laptop'). Whole words, the number large."""
    extra = {"gpu", "graphics", "generation", "edition", "workstation", "server", "with", "design", "nvidia", "geforce", "amd", "intel", "(tm)", "(r)"}
    words = [w for w in gpu.split() if w.lower() not in extra] or gpu.split()
    at = next((i for i, w in enumerate(words) if any(c.isdigit() for c in w)), 0)

    def fit(some, most=9):
        line = ""
        for w in some:
            if len(f"{line} {w}".strip()) > most:
                break
            line = f"{line} {w}".strip()
        return line
    number = words[at] if len(words[at]) <= 8 else words[at].split("-")[0][:8]
    return fit(words[:at]), number, fit(words[at + 1:])


class Computer(Gtk.Widget):
    """What the model runs on, drawn: this graphics card by name, or a processor with as many cores as there are."""
    __gtype_name__ = "VxComputer"

    def __init__(self, gpu, cores):
        super().__init__(width_request=290, height_request=132, valign=Gtk.Align.CENTER, halign=Gtk.Align.END)
        self.gpu, self.cores = gpu, cores
        self.update_property([Gtk.AccessibleProperty.LABEL], [gpu or f"Processor with {cores} threads"])
        self.set_tooltip_text(gpu)

    def do_snapshot(self, s):
        ink, paper = self.get_color(), rgba("#FFD61F")
        (self.card if self.gpu else self.processor)(s, ink, paper)

    def card(self, s, ink, paper):
        bar(s, 0, 2, 7, 128, ink)
        box = Gsk.RoundedRect()
        box.init_from_rect(Graphene.Rect().init(14, 10, 276, 100), 14)
        s.push_rounded_clip(box)
        s.append_color(ink, box.bounds)
        s.pop()
        for i in range(14):
            s.append_color(ink, Graphene.Rect().init(66 + i * 9, 110, 6, 11))
        for x in (72, 232):
            s.append_fill(circle(x, 60, 38), Gsk.FillRule.WINDING, paper)
            blades = Gsk.PathBuilder()
            for k in range(7):
                a = k * 2 * math.pi / 7
                blades.move_to(x + 11 * math.cos(a), 60 + 11 * math.sin(a))
                blades.quad_to(x + 25 * math.cos(a + .15), 60 + 25 * math.sin(a + .15), x + 33 * math.cos(a + .62), 60 + 33 * math.sin(a + .62))
            line = Gsk.Stroke.new(6)
            line.set_line_cap(Gsk.LineCap.ROUND)
            s.append_stroke(blades.to_path(), line, ink)
            s.append_fill(circle(x, 60, 11), Gsk.FillRule.WINDING, ink)
        above, big, below = card_name(self.gpu)
        write(self, s, big, 20 if len(big) < 6 else 15 if len(big) < 8 else 13, 152, 66, paper)
        for text, y in ((above, 48), (below, 84)):
            if text:
                write(self, s, text, 12, 152, y, paper, 640)

    def processor(self, s, ink, paper):
        for i in range(8):
            for x, y, w, h in ((176 + i * 13, 0, 6, 12), (176 + i * 13, 120, 6, 12), (164, 16 + i * 13, 12, 6), (278, 16 + i * 13, 12, 6)):
                s.append_color(ink, Graphene.Rect().init(x, y, w, h))
        box = Gsk.RoundedRect()
        box.init_from_rect(Graphene.Rect().init(172, 8, 110, 116), 14)
        s.push_rounded_clip(box)
        s.append_color(ink, box.bounds)
        s.pop()
        n = min(self.cores, 36)
        side = math.ceil(math.sqrt(n))
        step = 84 / side
        for i in range(n):
            bar(s, 185 + i % side * step, 24 + i // side * step, step - 5, step - 5, paper)


class Memory(Gtk.Widget):
    """The memory of the graphics card: Wordkeep's parts solid, other apps lighter, the rest free."""
    __gtype_name__ = "VxMemory"

    def __init__(self, parts, total):
        super().__init__(hexpand=True, height_request=12)
        self.parts, self.total = parts, total

    def do_snapshot(self, s):
        w, h, ink = self.get_width(), self.get_height(), self.get_color()
        box = Gsk.RoundedRect()
        box.init_from_rect(Graphene.Rect().init(0, 0, w, h), h / 2)
        s.push_rounded_clip(box)
        soft = ink.copy()
        soft.alpha = .14
        s.append_color(soft, box.bounds)
        x = 0
        for size, alpha in self.parts:
            part = ink.copy()
            part.alpha = alpha
            wide = size / self.total * w
            if wide >= 1:
                s.append_color(part, Graphene.Rect().init(x, 0, max(2, wide - 2), h))
            x += wide
        s.pop()


class Ring(Gtk.Widget):
    """A download on its way, with a small square inside to stop it."""
    __gtype_name__ = "VxRing"

    def __init__(self, part=0.0):
        super().__init__(width_request=24, height_request=24, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        self.part = part

    def set(self, part):
        self.part = part
        self.queue_draw()

    def do_snapshot(self, s):
        ink = self.get_color()
        faint = ink.copy()
        faint.alpha = .18
        line = Gsk.Stroke.new(2.6)
        line.set_line_cap(Gsk.LineCap.ROUND)
        s.append_stroke(circle(12, 12, 10), line, faint)
        a = 2 * math.pi * min(.999, max(.02, self.part))
        b = Gsk.PathBuilder()
        b.move_to(12, 2)
        b.svg_arc_to(10, 10, 0, a > math.pi, True, 12 + 10 * math.sin(a), 12 - 10 * math.cos(a))
        s.append_stroke(b.to_path(), line, ink)
        bar(s, 8.500, 8.500, 7, 7, ink)


class Tabs(Gtk.Box):
    """A few choices in one strip. One raised piece slides to what is chosen."""
    __gtype_name__ = "VxTabs"

    def __init__(self, items, act):
        super().__init__(homogeneous=True, halign=Gtk.Align.START, valign=Gtk.Align.CENTER, accessible_role=Gtk.AccessibleRole.TAB_LIST)
        self.add_css_class("tabs")
        self.keys, self.act, self.buttons, self.icons, self.at = [k for k, *_ in items], act, [], [], 0.0
        for key, text, icon in items:
            inside = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
            inside.append(Icon(icon, 19))
            self.icons.append(inside.get_first_child())
            inside.append(Gtk.Label(label=text))
            b = Gtk.Button(child=inside, accessible_role=Gtk.AccessibleRole.TAB)
            b.connect("clicked", lambda _b, k=key: self.choose(k))
            self.append(b)
            self.buttons.append(b)
        target = Adw.CallbackAnimationTarget.new(self.move)
        self.slide = Adw.TimedAnimation.new(self, 0, 0, 220, target)
        self.slide.set_easing(Adw.Easing.EASE_OUT_CUBIC)
        self.key = self.keys[0]
        self.tell()

    def narrow(self, on):
        """Words only, where five choices with pictures do not fit."""
        for icon in self.icons:
            icon.set_visible(not on)

    def move(self, value):
        self.at = value
        self.queue_draw()

    def tell(self):
        for k, b in zip(self.keys, self.buttons):
            b.update_state([Gtk.AccessibleState.SELECTED], [int(k == self.key)])

    def choose(self, key):
        if key == self.key:
            return
        self.key = key
        self.slide.set_value_from(self.at)
        self.slide.set_value_to(self.keys.index(key))
        self.slide.play()
        self.tell()
        self.act(key)

    def do_snapshot(self, s):
        first = self.buttons[0]
        ok, r = first.compute_bounds(self)
        if ok:
            piece = Gsk.RoundedRect()
            piece.init_from_rect(Graphene.Rect().init(r.get_x() + self.at * r.get_width(), r.get_y(), r.get_width(), r.get_height()), 9)
            s.append_outset_shadow(piece, rgba("#000000", .16), 0, 1, 0, 4)
            light = self.get_color().red < .5
            s.push_rounded_clip(piece)
            s.append_color(rgba("#FFFFFF" if light else "#3A4048"), piece.bounds)
            s.pop()
        Gtk.Box.do_snapshot(self, s)


class Mark(Gtk.Widget):
    """The hamster in the colour of the text, on the colour behind it."""
    __gtype_name__ = "VxMark"
    BODY = [Gsk.Path.parse(p) for p in (
        "M44 54a19 19 0 1 0 38 0a19 19 0 1 0-38 0z", "M118 54a19 19 0 1 0 38 0a19 19 0 1 0-38 0z",
        "M100 36c40 0 58 26 60 52 20 8 28 24 26 42-3 26-26 35-50 35H64c-24 0-47-9-50-35-2-18 6-34 26-42 2-26 20-52 60-52z")]
    FACE = [Gsk.Path.parse(p) for p in (
        "M22 126a33 29 0 1 0 66 0a33 29 0 1 0-66 0z", "M112 126a33 29 0 1 0 66 0a33 29 0 1 0-66 0z",
        "M71 80a8 8 0 1 0 16 0a8 8 0 1 0-16 0z", "M113 80a8 8 0 1 0 16 0a8 8 0 1 0-16 0z",
        "M93 98h14q4 0 1 4l-5 6q-3 3-6 0l-5-6q-3-4 1-4z", "M92 128h16v10q0 6-7 6h-2q-7 0-7-6z")]

    def __init__(self, size=32):
        super().__init__(width_request=size, height_request=size, valign=Gtk.Align.CENTER)
        self.size = size

    def do_snapshot(self, s):
        ink = self.get_color()
        light = ink.red + ink.green + ink.blue > 1.5
        s.scale(self.size / 176, self.size / 176)
        s.translate(Graphene.Point().init(-12, -14))
        for p in self.BODY:
            s.append_fill(p, Gsk.FillRule.WINDING, ink)
        for p in self.FACE:
            s.append_fill(p, Gsk.FillRule.WINDING, rgba("#000000" if light else "#FFFFFF"))


class Voice(Gtk.Widget):
    """The last few seconds of the microphone, newest at the right."""
    __gtype_name__ = "VxVoice"
    STEP = 9

    def __init__(self):
        super().__init__(hexpand=True, height_request=64)
        self.levels = []

    def add(self, level):
        self.levels = (self.levels + [level])[-400:]
        self.queue_draw()

    def clear(self):
        self.levels = []
        self.queue_draw()

    def do_snapshot(self, s):
        w, h, color = self.get_width(), self.get_height(), self.get_color()
        n = max(1, w // self.STEP)
        shown = [0] * (n - len(self.levels)) + self.levels[-n:]
        for i, v in enumerate(shown):
            tall = max(4, v * h)
            bar(s, i * self.STEP, (h - tall) / 2, 4, tall, color)


class DayStrip(Gtk.Widget):
    """00:00 to 24:00, a mark for each dictation as wide as it was long."""
    __gtype_name__ = "VxDayStrip"

    def __init__(self, marks):
        super().__init__(hexpand=True, height_request=5)
        self.marks = marks

    def do_snapshot(self, s):
        w, h, ink = self.get_width(), self.get_height(), self.get_color()
        faint = ink.copy()
        faint.alpha = .13
        bar(s, 0, 0, w, h, faint)
        for start, seconds in self.marks:
            at = start / 86400 * w
            bar(s, min(at, w - 3), 0, max(3, seconds / 86400 * w), h, ink)
