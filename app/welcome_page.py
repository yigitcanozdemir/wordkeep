"""The first start: check the keys and the microphone, name some names while the speech model arrives, read them aloud."""
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

import languages  # noqa: E402
import models  # noqa: E402
import place  # noqa: E402
import start  # noqa: E402
import store  # noqa: E402
import tidy  # noqa: E402
from words import computer, order, tr  # noqa: E402
from draw import Icon, Mark, Memory  # noqa: E402
from models_page import pick_folder  # noqa: E402
from parts import Words, box, button, empty, info, label  # noqa: E402


class WelcomePage(Gtk.Box):
    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win, self.model, self.ready, self.pc, self.code, self.mics = win, None, False, None, "en", None
        self.asking = False  # the first page is on the screen
        self.tidy = self.place = self.moving = None  # tidy: a model, or None for the simple rules
        self.names = []  # typed before going back to the first page

    def open(self):
        """The computer is looked at off the interface thread; the page is there at once."""
        self.taken = start.take_shortcut()
        spoken = computer()
        self.code = spoken if spoken in languages.NAMES else "en"
        self.basics()

        found = {}

        def look():
            found.update(pc=models.computer(), mics=store.microphones(), place=place.now())
            return True, ""

        def seen(*_):
            self.pc, self.mics, self.place = found.get("pc"), found.get("mics", []), found.get("place")
            if self.pc:
                best = tidy.best(self.pc)
                self.tidy = best if best and best.installed else None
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
        self.go = button(tr("Set it up"), self.fetch, "btn", "solid")
        if self.model:
            every = sorted(languages.speakers(self.code), key=lambda m: m is not languages.best(self.code, self.pc))
            rows.append(self.row(Icon("chip", 22), tr("Speech model"), self.pick(every, self.model, "model"), about=tr("The first one fits this computer best. It is downloaded once and works "
                                 "without the internet. You can change it later.")))
            rows.append(self.row(Icon("broom", 22), tr("Tidying"), self.pick([None, *tidy.fits(self.pc)], self.tidy, "tidy"),
                                 about=tr("It drops “um” and stutters and fixes names, and never rewords you. Simple rules need no download. A model does it better.")))
            self.where, self.free = label("", "sub", "small", ellipsize=Pango.EllipsizeMode.MIDDLE), label("", "sub", "small")
            self.move = button(tr("Change||another folder"), self.pick_folder, "btn")
            texts = box(box(label(tr("Models folder"), "strong"), info(tr("Models are large. They can be on another disk, as long as it is connected when you log in.")), gap=4),
                        box(self.where, self.free, gap=14), vertical=True, gap=2, hexpand=True, margin_top=12, margin_bottom=12)
            rows.append(box(Icon("disk", 22), texts, self.move, gap=14, classes=("setrow",)))
            self.check()
        else:
            rows.append(self.row(Icon("chip", 22), tr("Speech model"), Gtk.Spinner(spinning=True)))
            self.go.set_sensitive(False)
        self.append(rows)
        self.append(box(self.go, margin_top=26))
        self.go.grab_focus()  # Enter is enough for whoever likes what they see

    def pick(self, every, now, what):
        """A list of models, each with its size, or that it is here already."""
        def text(m):
            return tr("Simple rules") if m is None else tr("{model}, already here", model=m.title) if m.installed else f"{m.title}, {models.size(m.size)}"
        d = Gtk.DropDown.new_from_strings([text(m) for m in every])
        d.set_selected(every.index(now))

        def chosen(*_):
            setattr(self, what, every[d.get_selected()])
            self.check()
        d.connect("notify::selected", chosen)
        return d

    def check(self):
        """Where the models go, and whether what was picked fits there."""
        at, free = self.place or (models.MODELS, 0)
        need = sum(m.size - models.begun(m) for m in (self.model, self.tidy) if m and not m.installed)
        fits = free is not None and (not need or free > need + 5 * 10**8)
        self.where.set_text(tr("Moving, {part}%", part=int(self.moving * 100)) if self.moving is not None else place.short(at))
        self.where.set_tooltip_text(str(at))
        self.free.set_text(tr("The disk with your models is not connected") if free is None else tr("{size} free", size=models.size(free)) if fits
                           else tr("{size} free, too little", size=models.size(free)))
        self.go.set_sensitive(fits and self.moving is None)
        self.move.set_sensitive(self.moving is None)

    def pick_folder(self):
        def begin():
            self.moving = 0.0
            self.check()

        def tell(part):
            if part - self.moving > .01:
                self.moving = part
                GLib.idle_add(lambda: self.check() and False)

        def end(ok, message):
            self.moving = None
            self.look_again()  # models that were in the new folder already are found
            if not ok:
                self.win.say(message)
        pick_folder(self.win, begin, tell, end)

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
        self.words = Words(self.names, self.win.field("", tr("Type a name, then Enter"), tr("A name you say often")), lambda: self.ready and self.finish())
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
        self.names = self.words.all()
        self.status.set_text(message)
        empty(self.line)
        self.line.append(box(button(tr("Try again"), self.again, "btn"), button(tr("Choose again"), self.back, "btn"), gap=10))

    def again(self):
        self.names = self.words.all()
        self.fetch()

    def back(self):
        """To the first page, for another model or folder."""
        self.names = self.words.all()
        self.look_again()

    def look_again(self):
        found = []
        models.background(lambda: (found.append(place.now()), (True, ""))[1], lambda *_: (setattr(self, "place", found[0] if found else self.place), self.basics()))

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
            if self.tidy:
                self.get_tidy(self.tidy)
        start.switch_on(started)

    def get_tidy(self, m):
        """The clean-up model comes last and nobody waits for it: until it is here, simple rules tidy."""
        app = self.win.get_application()
        app.hold()  # it is downloaded and put to use also when the window is closed

        def done(ok, message):
            app.release()
            if app.win and (ok or message):
                app.win.say(tr("{model} is in use", model=m.title) if ok else message)
        if not m.installed:
            self.line.append(label(tr("{model} is on its way too. Until it is here, simple rules tidy your text.", model=m.title), "sub", "small", wrap=True))
        tidy.get(m, done)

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
