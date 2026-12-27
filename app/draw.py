"""Drawn parts: line icons, the live voice, and the small strip of a day."""
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Graphene, Gsk, Gtk  # noqa: E402

ICONS = {  # 24 x 24, one stroke; "f:" parts are filled
    "history": "M4 6.500h16M4 12h16M4 17.500h9",
    "names": "M4.500 5.500a2 2 0 0 1 2-2h13v17h-13a2 2 0 0 1-2-2zM4.500 18.500a2 2 0 0 1 2-2h13M9 8h6",
    "settings": "M4 7.500h9M19 7.500h1M4 16.500h1M11 16.500h9M13 7.500a3 3 0 1 0 6 0a3 3 0 1 0-6 0M5 16.500a3 3 0 1 0 6 0a3 3 0 1 0-6 0",
    "models": "M12 3.5l7.500 4.200v8.600L12 20.500l-7.500-4.200V7.700zM4.800 7.900L12 12l7.200-4.100M12 12v8.300",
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
