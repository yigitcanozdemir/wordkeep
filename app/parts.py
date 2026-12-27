"""Small builders used by every page."""
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk, Pango  # noqa: E402

from draw import Icon  # noqa: E402
from words import tr  # noqa: E402


def label(text="", *classes, **props):
    props.setdefault("xalign", 0)
    w = Gtk.Label(label=text, **props)
    for c in classes:
        w.add_css_class(c)
    return w


def box(*children, vertical=False, gap=0, classes=(), **props):
    w = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL, spacing=gap, **props)
    for c in classes:
        w.add_css_class(c)
    for c in children:
        w.append(c)
    return w


def button(text, act, *classes, icon=None, tip=None, **props):
    inside = box(gap=9, halign=Gtk.Align.CENTER)
    if icon:
        inside.append(Icon(icon, 20))
    if text:
        inside.append(label(text))
    b = Gtk.Button(child=inside, valign=Gtk.Align.CENTER, **props)
    for c in classes or (("btn",) if text else ("icon",)):
        b.add_css_class(c)
    if tip:
        b.set_tooltip_text(tip)
        b.update_property([Gtk.AccessibleProperty.LABEL], [tip])
    b.connect("clicked", lambda *_: act())
    return b


def esc(text):
    return GLib.markup_escape_text(text)


def empty(container):
    while child := container.get_first_child():
        container.remove(child)


def info(text):
    """An explanation for whoever wants it, behind a small sign."""
    words = label(text, wrap=True, max_width_chars=34)
    b = Gtk.MenuButton(child=Icon("info", 19), tooltip_text=text, valign=Gtk.Align.CENTER, has_frame=False,
                       popover=Gtk.Popover(child=box(words, classes=("form",)), has_arrow=False))
    b.add_css_class("info")
    b.update_property([Gtk.AccessibleProperty.LABEL], [text])
    return b


class Words(Gtk.Box):
    """A list of words, each its own tag. Enter adds what was typed; Enter with nothing typed calls done()."""
    __gtype_name__ = "VxWords"

    def __init__(self, words, field, done):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.words, self.field, self.done = list(words), field, done
        self.tags = Adw.WrapBox(child_spacing=6, line_spacing=6, natural_line_length=340)
        self.append(self.tags)
        self.append(field)
        field.connect("activate", self.enter)
        field.connect("changed", self.typed)
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.key)
        field.add_controller(keys)
        self.draw()

    def draw(self):
        self.tags.remove_all()
        for w in self.words:
            text = label(w, "strong", ellipsize=Pango.EllipsizeMode.END)
            self.tags.append(box(text, button("", lambda w=w: self.drop(w), "icon", icon="close", tip=tr("Remove {word}", word=w)), gap=2, classes=("heardtag",)))
        self.tags.set_visible(bool(self.words))

    def drop(self, word):
        self.words.remove(word)
        self.draw()
        self.field.grab_focus()

    def take(self, text):
        """Turns typed text into tags. A pasted list with commas becomes several."""
        for w in (" ".join(part.split()) for part in text.split(",")):
            if w and w.lower() not in (x.lower() for x in self.words):
                self.words.append(w)
        self.draw()

    def typed(self, field):
        text = field.get_text()
        if "," in text:
            self.take(text)
            GLib.idle_add(lambda: field.set_text("") and False)

    def enter(self, field):
        if not field.get_text().strip():
            self.done()
            return
        self.take(field.get_text())
        field.set_text("")

    def key(self, _keys, value, _code, _state):
        if value == Gdk.KEY_BackSpace and not self.field.get_text() and self.words:
            self.drop(self.words[-1])
            return True
        return False

    def all(self):
        """The tags and what is still in the field, so Save never loses a typed word."""
        self.take(self.field.get_text())
        return self.words
