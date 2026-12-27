"""Small builders used by every page."""
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

from draw import Icon  # noqa: E402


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
