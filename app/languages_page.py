"""Settings, Languages: which two are at hand, the model of each, and the keys that swap them."""
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

import languages  # noqa: E402
import models  # noqa: E402
import store  # noqa: E402
from words import order, tr  # noqa: E402
from draw import Icon, Logo, Memory, Tabs  # noqa: E402
from parts import box, button, empty, info, label  # noqa: E402


class Languages(Gtk.Box):
    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win, self.pc, self.busy, self.sure = win, None, False, False
        c = store.config()
        self.codes = (store.pair() + [None])[:2]
        self.chosen = {code: languages.model(code, c) for code in self.codes if code}
        self.before = (list(self.codes), dict(self.chosen))
        self.draw()

        def look():
            self.pc = models.computer()
            return True, ""

        def known(*_):
            for code in self.codes:
                if code and not self.chosen.get(code) and code not in store.pair():  # chosen before the computer was known
                    self.chosen[code] = languages.best(code, self.pc)
            self.draw()
        models.background(look, known)

    def row(self, icon, title, control, first=False, about=None):
        name = box(icon, label(title, "strong"), gap=14, hexpand=True)
        if about:
            name.append(info(about))
        control.set_valign(Gtk.Align.CENTER)
        control.update_property([Gtk.AccessibleProperty.LABEL], [title])
        self.append(box(name, control, gap=20, classes=("setrow", "first") if first else ("setrow",)))

    def pick(self, options, now, act):
        values = [v for v, _t in options]
        d = Gtk.DropDown.new_from_strings([t for _v, t in options])
        d.set_enable_search(len(options) > 12)
        d.set_expression(Gtk.PropertyExpression.new(Gtk.StringObject, None, "string"))
        d.set_selected(values.index(now) if now in values else Gtk.INVALID_LIST_POSITION)
        d.connect("notify::selected", lambda d, _p: act(values[d.get_selected()]) if d.get_selected() < len(values) else None)
        d.set_sensitive(not self.busy)
        return d

    def draw(self):
        empty(self)
        both = store.pair()
        if len(both) == 2:
            on = Tabs([(code, languages.name(code), "mic") for code in both], lambda _k: self.swap())
            if store.language() != both[0]:
                on.key, on.at = both[1], 1.0
                on.tell()
            self.row(Icon("globe", 22), tr("On now"), on, first=True)
        names = sorted(((code, languages.name(code)) for code in languages.NAMES), key=lambda n: order(n[1]))
        for i, code in enumerate(self.codes):
            other = self.codes[1 - i]
            options = ([(None, tr("None"))] if i else []) + [n for n in names if n[0] != other]
            self.row(Icon("globe", 22), tr("Second language") if i else tr("Language"), self.pick(options, code, lambda v, i=i: self.language(i, v)), first=not i and len(both) < 2)
            if code:
                m = self.chosen.get(code)
                fits = [(x, x.title if x.installed else f"{x.title}, {models.size(x.size)}") for x in languages.speakers(code)]
                self.row(Logo(m.logo, m.title, 22) if m else Icon("chip", 22), tr("Model for {language}", language=languages.name(code)),
                         self.pick(fits, m, lambda v, code=code: self.model(code, v)), about=tr("Only models that speak it are listed"))
        if len(both) == 2:
            keys = Gtk.Button(child=self.win.keycaps(store.SWAP), tooltip_text=tr("Choose the keys"))
            keys.connect("clicked", lambda b: self.win.change_keys(b, store.SWAP))
            self.row(Icon("keyboard", 22), tr("Swap the language"), keys, about=tr("Your talking keys stay the same"))
        self.status, self.line = label("", "sub", "small", wrap=True), box()
        self.save = button(tr("Use them") if self.codes[1] else tr("Use it"), self.apply, "btn", "solid")
        self.append(box(self.status, self.line, box(self.save), vertical=True, gap=10, margin_top=20))
        self.save.set_visible((self.codes, self.chosen) != self.before and not self.busy)

    def language(self, i, code):
        self.codes[i] = code
        if code and self.pc and not self.chosen.get(code):
            self.chosen[code] = languages.best(code, self.pc)
        self.chosen = {c: self.chosen.get(c) for c in self.codes if c}
        self.draw()

    def model(self, code, m):
        self.chosen[code] = m
        self.draw()

    def swap(self):
        if store.swap():
            self.win.language_changed()
        else:
            self.win.say(tr("Your desktop did not accept the change of the shortcut") if store.state() in ("idle", "off", "stopped") else tr("Finish your dictation first"))
            self.draw()

    def apply(self):
        """Downloads what is missing, one after the other, then puts the languages in use."""
        if models.moving:
            self.applied(False, tr("Wait until the models have moved"))
            return
        self.busy = True
        self.draw()
        missing = next((m for m in self.chosen.values() if m and not m.installed), None)
        if not missing:
            self.status.set_text(tr("Trying it"))
            languages.choose(*self.codes, self.chosen, self.applied)
            return

        def tell(part):
            self.status.set_text(tr("Getting {model}, {have} of {all}", model=missing.title, have=models.size(int(part * missing.size)), all=models.size(missing.size)))
            empty(self.line)
            self.line.append(Memory(((part, 1),), 1))
        tell(0)
        d = models.Download.active.get(missing.name) or models.Download(missing, lambda *_: None)
        d.listeners.append(tell)
        d.after.append(lambda ok, message: self.apply() if ok else self.applied(False, message or tr("The download stopped")))

    def applied(self, ok, message):
        self.busy = False
        if ok:
            self.before = (list(self.codes), dict(self.chosen))
        self.draw()
        self.win.language_changed()
        self.win.say(tr("Ready") if ok else message)
