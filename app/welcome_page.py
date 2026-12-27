"""The first start: check the keys and the microphone, name some names while the speech model arrives, read them aloud."""
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

import languages  # noqa: E402
import models  # noqa: E402
import start  # noqa: E402
import store  # noqa: E402
from words import computer, order, tr  # noqa: E402
from draw import Icon, Logo, Mark, Memory  # noqa: E402
from parts import Words, box, button, empty, info, label  # noqa: E402


class WelcomePage(Gtk.Box):
    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win, self.model, self.ready, self.pc, self.code, self.mics = win, None, False, None, "en", None
        self.asking = False  # the first page is on the screen

    def open(self):
        """The computer is looked at off the interface thread; the page is there at once."""
        self.taken = start.take_shortcut()
        spoken = computer()
        self.code = spoken if spoken in languages.NAMES else "en"
        self.basics()

        found = {}

        def look():
            found.update(pc=models.computer(), mics=store.microphones())
            return True, ""

        def seen(*_):
            self.pc, self.mics = found.get("pc"), found.get("mics", [])
            if self.asking and self.pc:
                self.speaks(self.code)
        models.background(look, seen)

    def row(self, icon, title, control, first=False, about=None):
        name = box(icon, label(title, "strong"), gap=14, hexpand=True)
        if about:
            name.append(info(about))
        control.set_valign(Gtk.Align.CENTER)
        control.update_property([Gtk.AccessibleProperty.LABEL], [title])
        return box(name, control, gap=20, classes=("setrow", "first") if first else ("setrow",))

    def basics(self):
        self.asking = True
        empty(self)
        self.append(box(Mark(64), margin_bottom=16))
        self.append(label(tr("Talk instead of typing"), "h1", wrap=True))
        rows = box(vertical=True, margin_top=22)
        keys = Gtk.Button(child=self.win.keycaps(), tooltip_text=tr("Change the keys"))
        keys.connect("clicked", self.win.change_keys)
        rows.append(self.row(Icon("keyboard", 22), tr("Press to talk, and again to stop"), keys, first=True))
        if self.taken:
            rows.append(label(tr("Ctrl and Space already belong to “{used}”, so choose other keys.", used=self.taken), "sub", "small", wrap=True, margin_bottom=12))
        names = sorted(((code, languages.name(code)) for code in languages.NAMES), key=lambda n: order(n[1]))
        speak = Gtk.DropDown.new_from_strings([n for _c, n in names])
        speak.set_expression(Gtk.PropertyExpression.new(Gtk.StringObject, None, "string"))
        speak.set_enable_search(True)
        speak.set_selected([c for c, _n in names].index(self.code))
        speak.connect("notify::selected", lambda d, _p: self.speaks(names[d.get_selected()][0]) if d.get_selected() < len(names) else None)
        rows.append(self.row(Icon("globe", 22), tr("I speak"), speak, about=tr("You can add a second language later, in Settings")))
        found, now = self.mics, store.microphone()
        if found is None:
            rows.append(self.row(Icon("mic", 22), tr("Microphone"), Gtk.Spinner(spinning=True)))
        elif found:
            values = [None] + [v for v, _t in found]
            choose = Gtk.DropDown.new_from_strings([tr("The usual one")] + [t for _v, t in found])
            choose.set_selected(values.index(now) if now in values else 0)
            choose.connect("notify::selected", lambda d, _p: store.set_microphone(values[d.get_selected()]) or self.win.say(tr("The microphone could not be changed")))
            rows.append(self.row(Icon("mic", 22), tr("Microphone"), choose))
        else:
            rows.append(self.row(Icon("mic", 22), tr("Microphone"), label(tr("None found"), "sub")))
        m = self.model
        rows.append(self.row(Logo(m.logo, m.title, 22), m.title, label(models.size(m.size), "sub"), about=tr("The speech model that fits this computer. It is downloaded once and works "
                             "without the internet. You can change it later.")) if m else self.row(Icon("chip", 22), tr("Speech model"), Gtk.Spinner(spinning=True)))
        self.append(rows)
        go = button(tr("Set it up"), self.fetch, "btn", "solid")
        go.set_sensitive(bool(m))
        self.append(box(go, margin_top=26))
        go.grab_focus()  # Enter is enough for whoever likes what they see

    def speaks(self, code):
        self.code = code
        if self.pc:
            self.model = languages.best(code, self.pc)
        self.basics()

    def fetch(self):
        """Names while the model is on its way."""
        m, self.asking = self.model, False
        empty(self)
        self.append(label(tr("Which names do you say often?"), "h1", wrap=True))
        self.append(label(tr("People, products, places. Three are enough."), "lead", wrap=True, margin_top=10))
        self.words = Words([], self.win.field("", tr("Type a name, then Enter"), tr("A name you say often")), lambda: self.ready and self.finish())
        self.words.set_margin_top(20)
        self.append(self.words)
        self.status, self.line = label("", "sub", "small", hexpand=True, wrap=True), box()
        self.next_button = button(tr("Next"), self.finish, "btn", "solid")
        self.append(box(self.status, self.line, vertical=True, gap=8, margin_top=34))
        self.append(box(self.next_button, margin_top=22))
        self.words.field.grab_focus()
        self.next_button.set_sensitive(False)
        self.ready = False
        if m.installed:
            self.switch_on()
            return

        def tell(part):
            self.status.set_text(tr("Getting {model}, {have} of {all}", model=m.title, have=models.size(int(part * m.size)), all=models.size(m.size)))
            empty(self.line)
            self.line.append(Memory(((part, 1),), 1))

        def done(ok, message):
            if ok:
                self.switch_on()
            else:
                self.failed(message or tr("The download stopped"))
        tell(0)
        models.Download(m, done).listeners.append(tell)

    def failed(self, message):
        names = self.words.all()
        self.status.set_text(message)
        empty(self.line)

        def again():
            self.fetch()
            self.words.take(",".join(names))
        self.line.append(button(tr("Try again"), again, "btn"))

    def switch_on(self):
        """The settings are written last, so a first start that was broken off begins again."""
        if not start.write_settings(self.model.engine, self.model.name, self.code):
            self.failed(tr("Your desktop did not accept the change of the shortcut"))
            return
        self.status.set_text(tr("Starting"))
        empty(self.line)

        def started(ok, message):
            if not ok:
                self.failed(message.splitlines()[-1][:140] if message else tr("The engine did not start"))
                return
            start.show_bar()
            self.status.set_text(tr("Ready. The small bar that shows it is listening appears after you next log in."))
            self.ready = True
            self.next_button.set_sensitive(True)
        start.switch_on(started)

    def finish(self):
        names = self.words.all()
        for name in names:
            store.save_name(name, store.names().get(name, []))
        self.win.names_changed()
        self.win.show_model()
        self.win.welcome(False)
        if names:
            self.win.read_aloud(*names[:5])
        else:
            self.win.go("history")
