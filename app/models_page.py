"""Models: what turns the voice into text, on this computer or online, and what tidies it."""
import os

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

import languages  # noqa: E402
import models  # noqa: E402
import place  # noqa: E402
from words import tr  # noqa: E402
import store  # noqa: E402
import tidy  # noqa: E402
from draw import Computer, Icon, Logo, Memory, Ring, Tabs  # noqa: E402
from parts import box, button, empty, info, label  # noqa: E402


def pick_folder(win, begin, tell, end):
    """Asks for a folder and moves the models there. begin() when it starts, tell(part) on the way, end(ok, message)."""
    def picked(dialog, result):
        try:
            target = dialog.select_folder_finish(result).get_path()
        except GLib.Error as e:
            if not (e.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED) or e.matches(Gtk.dialog_error_quark(), Gtk.DialogError.CANCELLED)):
                win.say(tr("Could not open the folder window"))
            return
        if not target or not os.access(target, os.W_OK):
            win.say(tr("Wordkeep cannot write there"))
            return
        begin()
        app = win.get_application()
        app.hold()  # closing the window does not end it halfway
        models.background(lambda: place.move(target, tell), lambda ok, message: (app.release(), end(ok, message)))
    Gtk.FileDialog(title=tr("Where to keep the models")).select_folder(win, None, picked)


class ModelsPage(Gtk.Box):
    TABS = (("here", "This computer", "chip"), ("online", "Online", "globe"), ("tidy", "Tidying", "broom"))

    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win, self.pc, self.busy, self.ollama, self.memory, self.all, self.moving, self.place = win, None, None, [], None, False, None, None
        self.tabs = Tabs([(key, tr(text), icon) for key, text, icon in self.TABS], lambda _key: self.draw())
        self.body = box(vertical=True)
        self.code, self.codes, self.speech = None, [], None
        self.heading = box(label(tr("Models"), "h1", hexpand=True), gap=14)
        self.append(self.heading)
        self.append(self.tabs)
        self.append(self.body)
        self.tabs.set_margin_top(18)

    def fill(self):
        """Draws at once with what is known, and again when the slower facts are in."""
        self.code = None
        self.draw()

        def look():
            self.pc = self.pc or models.computer()
            self.memory = models.memory(self.pc)
            self.ollama = models.ollama_models()
            self.place = place.now()  # a sleeping disk takes a while to answer
            return True, ""
        models.background(look, lambda *_: self.draw())

    def draw(self):
        empty(self.body)
        for d in models.Download.active.values():
            d.listeners.clear()
        self.choose_language()
        getattr(self, "draw_" + self.tabs.key)(*languages.current(code=self.language()))

    def language(self):
        """Whose models are shown. That is not always the language that is on: looking here never swaps it."""
        return self.code if self.code in store.pair() else store.language()

    def choose_language(self):
        """With two languages at hand, each has its own model. The clean-up is the same for both."""
        codes = store.pair()
        if codes != self.codes:
            self.codes = codes
            if self.speech:
                self.heading.remove(self.speech)
            self.speech = Tabs([(code, languages.name(code), "mic") for code in codes], self.show_language) if len(codes) > 1 else None
            if self.speech:
                self.speech.narrow(self.win.narrow)
                self.heading.append(self.speech)
        if not self.speech:
            return
        self.speech.set_visible(self.tabs.key != "tidy")
        code = self.language()
        if self.speech.key != code:
            self.speech.key = code
            self.speech.tell()
            self.speech.move(float(codes.index(code)))

    def show_language(self, code):
        self.code = code
        self.draw()

    def grid(self, cells):
        g = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=1, max_children_per_line=2,
                        column_spacing=10, row_spacing=2, margin_top=16)
        for c in cells:
            g.append(c)
            c.get_parent().set_focusable(False)
        self.body.append(g)

    def cell(self, logo, title, facts, state, act, tip, extra=()):
        """One choice. The whole cell is the button; the sign at its end says what a tap does."""
        texts = box(label(title, "strong", ellipsize=Pango.EllipsizeMode.END), vertical=True, gap=3, hexpand=True, valign=Gtk.Align.CENTER)
        if facts:
            texts.append(box(*facts, gap=12))
        b = Gtk.Button(child=box(box(logo, classes=("logo",), valign=Gtk.Align.CENTER), texts, state, gap=14), hexpand=True, tooltip_text=tip)
        b.add_css_class("cell")
        b.update_property([Gtk.AccessibleProperty.LABEL], [f"{title}. {tip}"])
        b.connect("clicked", lambda *_: act and act(b))
        return box(b, *extra) if extra else b

    def fact(self, icon, text):
        return box(Icon(icon, 15), label(text, "small"), gap=5, classes=("sub",))

    def half(self, m, remove=models.remove):
        """(what a stopped download has, a button that deletes it), or nothing."""
        have = models.begun(m)
        if not have:
            return [], ()
        bin = button("", lambda: self.ask_delete(bin, m, remove, have), icon="bin", tip=tr("Delete {model}", model=m.title))
        return [label(tr("{at} of {all}", at=models.size(have), all=models.size(m.size)), "sub", "small")], (bin,)

    def sign(self, icon):
        return Icon(icon, 22)

    def chosen(self):
        return box(Icon("check", 17), classes=("chosen",), valign=Gtk.Align.CENTER)

    # ---- on this computer

    def draw_here(self, kind, now):
        self.body.append(self.hero(kind, now))
        code = self.language()
        best = self.pc and languages.best(code, self.pc)
        every = sorted(languages.speakers(code), key=lambda m: m is not best)
        # The best one, what is here already, and enough others for a choice. The rest on request.
        first = [m for m in every if m in (best, now) or m.installed or models.begun(m) or m.name in models.Download.active]
        first += [m for m in every if m not in first][:max(0, 4 - len(first))]
        shown = every if self.all or len(every) - len(first) < 2 else [m for m in every if m in first]
        self.grid(self.local(m, now, m is best) for m in shown)
        if len(shown) < len(every):
            self.body.append(box(button(tr("More models"), self.show_all, "btn"), margin_top=12))
        self.folder()

    def show_all(self):
        self.all = True
        self.draw()

    def folder(self):
        """Where the models are kept, and the way to another disk."""
        if not self.place:
            return
        at, free = self.place
        text = tr("Moving, {part}%", part=int(self.moving * 100)) if self.moving is not None else place.short(at)
        self.where = label(text, "sub", "small", ellipsize=Pango.EllipsizeMode.MIDDLE, tooltip_text=str(at))
        note = tr("The disk with your models is not connected") if free is None else tr("{size} free", size=models.size(free))
        texts = box(box(label(tr("Models folder"), "strong"), info(tr("Models are large. They can be on another disk, as long as it is connected when you log in.")), gap=4), self.where, vertical=True, gap=2, hexpand=True)
        move = button(tr("Move"), self.pick_folder, "btn")
        move.set_sensitive(not self.busy and free is not None)
        for w in (note := label(note, "sub", "small"), move):
            w.set_valign(Gtk.Align.CENTER)
        self.body.append(box(Icon("disk", 22), texts, note, move, gap=14, classes=("setrow", "first"), margin_top=24))

    def pick_folder(self):
        def begin():
            self.moving = 0.0
            self.wait("folder")

        def tell(part):
            if part - self.moving > .01:
                self.moving = part
                GLib.idle_add(lambda: self.where.set_text(tr("Moving, {part}%", part=int(part * 100))) and False)

        def end(ok, message):
            self.busy = self.moving = None
            self.fill()
            self.win.show_model()
            self.win.say(tr("Your models have moved") if ok else message)
        pick_folder(self.win, begin, tell, end)

    def hero(self, kind, now):
        """The model in use on the machine it runs on, and how much of the memory that takes."""
        pc, mem = self.pc or {"gpu": None, "cores": 8, "vram": 0}, self.memory
        title = now if kind == "other" else now.title
        logo = Logo(getattr(now, "logo", None) or getattr(now, "id", ""), title, 34)
        top = box(logo, label(title, "words", wrap=True, valign=Gtk.Align.CENTER), gap=14, hexpand=True, valign=Gtk.Align.CENTER)
        art = Computer(pc["gpu"], pc["cores"]) if self.pc else box(height_request=132)
        if kind == "online":
            art = box(Icon("mic", 46), label("· · ·", "words"), Icon("globe", 72), gap=16, height_request=132, halign=Gtk.Align.END)
        tile = box(box(top, art, gap=20), vertical=True, gap=16, classes=("tile", "rest"), margin_top=18)
        if mem and mem["total"] and kind != "online":
            mine = mem["speech"] + mem["tidy"]
            other = max(0, mem["used"] - mine)
            tile.append(Memory(((mem["speech"], 1), (mem["tidy"], .62), (other, .3)), mem["total"]))
            legend = box(gap=20)
            for icon, size, tip in (("mic", mem["speech"], tr("Speech")), ("broom", mem["tidy"], tr("Tidying"))):
                if size:
                    legend.append(box(Icon(icon, 17), label(models.size(size), "strong"), gap=6, tooltip_text=tip))
            legend.append(box(hexpand=True))
            legend.append(label(tr("{size} free", size=models.size(mem["total"] - mem["used"])), "strong"))
            tile.append(legend)
        return tile

    def local(self, m, now, best):
        facts = [self.fact("globe", "EN" if m.speaks == {"en"} else str(len(m.speaks)))]
        facts.append(self.fact("disk", models.size(m.size)))
        if best:
            facts.insert(0, label(tr("Best fit"), "tag"))
        logo, d = Logo(m.logo, m.title), models.Download.active.get(m.name)
        if d:
            ring = Ring(d.part)
            d.listeners.append(ring.set)
            return self.cell(logo, m.title, facts, ring, lambda _b: d.stop(), tr("Stop the download"))
        if self.busy is m:
            return self.cell(logo, m.title, facts, Gtk.Spinner(spinning=True), None, tr("Switching"))
        if not m.installed:
            some, bin = self.half(m)
            return self.cell(logo, m.title, some or facts, self.sign("download"), lambda _b: self.download(m), tr("{about}. Download", about=tr(m.about)), bin)
        if m is now:
            return self.cell(logo, m.title, facts, self.chosen(), None, tr("{about}. In use", about=tr(m.about)))
        bin = button("", lambda: self.ask_delete(bin, m), icon="bin", tip=tr("Delete {model}", model=m.title))
        return self.cell(logo, m.title, facts, self.sign("ring"), lambda _b: self.busy or (self.wait(m), languages.use(m, self.switched(m.title, self.language()), self.language())),
                         tr("{about}. Use it", about=tr(m.about)), () if languages.used(m) else (bin,))

    # ---- online

    def draw_online(self, kind, now):
        self.body.append(box(Icon("mic", 20), Icon("globe", 20), label(tr("Your voice goes to the company you pick."), hexpand=True),
                             info(tr("They may charge you. Your key stays in a private file on this computer, and Wordkeep always shows “Online” while you use one.")),
                             gap=10, classes=("sub",), margin_top=20))
        cells = []
        for o in models.ONLINE:
            logo = Icon("server", 24) if o.id == "custom" else Logo(o.id, tr(o.title))
            if self.busy is o:
                state, tip = Gtk.Spinner(spinning=True), tr("Trying it")
            elif o is now:
                state, tip = self.chosen(), tr("In use. Change it")
            elif models.has_key(o):
                state, tip = self.sign("ring"), tr("Use it")
            else:
                state, tip = self.sign("key"), tr("Set up") if o.id == "custom" else tr("Add your key")
            cells.append(self.cell(logo, tr(o.title), [label(tr(o.about), "sub", "small", ellipsize=Pango.EllipsizeMode.END, max_width_chars=16)], state,
                                   lambda b, o=o: self.busy or self.online_form(b, o), tip))
        self.grid(cells)

    def wait(self, what):
        """Nothing else can be switched while one switch is being tried."""
        self.busy = what
        self.draw()

    def switched(self, title, code=None):
        """code: the language it is for, said only when there are two."""
        good = tr("{model} is in use for {language}", model=title, language=languages.name(code)) if code and len(store.pair()) > 1 else tr("{model} is in use", model=title)

        def done(ok, message):
            self.busy = None
            self.draw()
            self.win.show_model()
            self.win.say(good if ok else message)
        return done

    def staying(self):
        """False, with a word about it, while the models are being moved."""
        if models.moving:
            self.win.say(tr("Wait until the models have moved"))
        return not models.moving

    def download(self, m):
        if not self.staying():
            return
        def done(ok, message):
            self.draw()
            if ok or message:
                self.win.say(tr("{model} is ready", model=m.title) if ok else message)
        models.Download(m, done)
        self.draw()

    def ask_delete(self, parent, m, remove=models.remove, frees=0):
        def yes():
            p.popdown()
            if self.staying():
                remove(m)
            self.draw()
        p = self.win.pop(parent, box(label(tr("Delete {model}? You can download it again.", model=m.title), wrap=True, max_width_chars=28),
                                     button(tr("Delete, frees {size}", size=models.size(frees or m.size)), yes, "btn", "bad"), vertical=True, gap=14, classes=("form",)))

    def online_form(self, parent, o):
        has, c, code = models.has_key(o), store.config(), self.language()
        part, whisper = c.get("whisper" if models.shared(o) else o.id, {}), c.get("whisper", {})
        mine = languages.service(code, c) is o
        used = any(languages.service(x, c) is o for x in store.pair())
        named = part.get("remote_model" if models.shared(o) else "model") if code == store.pair()[0] else c.get("profiles", {}).get(store.profile(code), {}).get("model")
        key = Gtk.PasswordEntry(placeholder_text=tr("Saved. Paste a new one to replace it") if has else tr("Paste your key"), show_peek_icon=True, hexpand=True)
        key.add_css_class("field")
        key.update_property([Gtk.AccessibleProperty.LABEL], [f"{o.title} key"])
        model = self.win.field((named or "") if mine else "", o.model or tr("The usual one"), tr("Model"))
        address = self.win.field(whisper.get("remote_endpoint", "") if used and o.id == "custom" else "", "https://…/v1", tr("Address"))
        rows = []
        if o.id == "custom":
            rows += [label(tr("Address"), "sub", "small"), address]
        rows += [label(tr("Key, if it needs one") if o.id == "custom" else tr("Key"), "sub", "small", margin_top=8 if rows else 0), key]
        if o.model is not None:
            rows += [label(tr("Model"), "sub", "small", margin_top=8), model]

        def go():
            if not (has or key.get_text().strip() or o.id == "custom"):
                key.grab_focus()
                return
            typed = key.get_text().strip(), model.get_text().strip(), address.get_text().strip()
            p.popdown()
            self.wait(o)
            languages.use_online(o, *typed, self.switched(tr(o.title), code), code)
        last = box(button(tr("Try it and use it"), go, "btn", "solid", hexpand=True), gap=8, margin_top=12)
        if has and not used:
            last.append(button(tr("Forget key"), lambda: (p.popdown(), models.forget_key(o, lambda ok, why: (self.draw(), self.win.say(tr("Key deleted") if ok else why)))), "btn", "bad"))
        p = self.win.pop(parent, box(*rows, last, vertical=True, gap=5, classes=("form",), width_request=340))
        for e in (key, model, address):
            e.connect("activate", lambda *_: go())
        (address if o.id == "custom" else key).grab_focus()

    # ---- tidying

    def draw_tidy(self, _kind, _now):
        t = models.tidy()
        kind = t["kind"]

        def use(choice, title):
            if not self.busy:
                self.wait("tidy-" + title)
                tidy.use_other(choice, self.switched(title))
        # What it does, shown on a sentence.
        said = label("", "example", wrap=True)
        said.set_markup(tr('So <s>um</s> I asked <s>cloud code</s> <span background="#FFD61F" foreground="#1C1600"> Claude Code </span> to fix the <s>the</s> tests'))
        self.body.append(box(said, info(tr("It drops “um” and stutters and fixes names. It can never reword you, whatever model you choose: Wordkeep checks every word.")),
                             gap=12, margin_top=26, margin_bottom=6))

        def pick(logo, title, facts, mine, choice, tip):
            return self.cell(logo, title, facts, self.chosen() if mine else self.sign("ring"), None if mine else lambda _b: use(choice, title), tr("In use") if mine else tip)
        self.grid([pick(Icon("broom", 24), tr("Simple rules"), [self.fact("bolt", tr("Instant"))], kind == "rules", {"kind": "rules"}, tr("No model. Fixes the names you taught it")), self.online_tidy(kind == "online", t)])
        best = self.pc and tidy.best(self.pc)
        self.body.append(label(tr("Wordkeep runs these"), "h2", margin_top=26))
        self.grid(self.own(m, kind == "own" and t["model"] == m.name, m is best) for m in tidy.MODELS)
        found, cells = self.ollama or ([(t["model"], 0)] if kind == "ollama" else []), []
        for name, size in found:
            title = name.removesuffix(":latest")
            logo = next((k for k in ("qwen", "mistral", "cohere") if name.startswith(k)), "ollama")
            facts = [self.fact("disk", models.size(size)), ] if size else [label(tr("Ollama is not running"), "sub", "small")]
            cells.append(pick(Logo(logo, title), title, facts, kind == "ollama" and t["model"] == name, {"kind": "ollama", "model": name}, tr("On this computer, with Ollama")))
        if cells:
            self.body.append(box(label(tr("From your Ollama"), "h2"), info(tr("Ollama is another program for running models. These are in it already, and it keeps them in its own folder.")), gap=4, margin_top=26))
            self.grid(cells)
        self.folder()

    def online_tidy(self, mine, t):
        state = Gtk.Spinner(spinning=True) if self.busy == "tidy" else self.chosen() if mine else self.sign("key")
        service = next((o.title for o in models.ONLINE if o.id == t.get("service")), "")
        return self.cell(Logo(t["service"], service) if mine else Icon("globe", 24), t["model"] if mine else tr("Online"), [
            label(service if mine else tr("Your text is sent there"), "sub", "small", ellipsize=Pango.EllipsizeMode.END, max_width_chars=22)], state,
            lambda b: self.busy or self.tidy_form(b, t), tr("In use. Change it") if mine else tr("Groq, OpenAI, Mistral or Together AI, with your own key"))

    def own(self, m, mine, best):
        """A clean-up model Wordkeep runs itself."""
        logo, d = Logo(m.logo, m.title), models.Download.active.get(m.name)
        facts = ([label(tr("Best fit"), "tag")] if best else []) + [self.fact("disk", models.size(m.size))]
        if d:
            ring = Ring(d.part)
            d.listeners.append(ring.set)
            return self.cell(logo, m.title, facts, ring, lambda _b: d.stop(), tr("Stop the download"))
        if self.busy is m:
            return self.cell(logo, m.title, [label(tr("The first time takes half a minute"), "sub", "small")], Gtk.Spinner(spinning=True), None, tr("Starting"))
        if not m.installed or not tidy.PROGRAM.exists():
            def got(ok, message):
                self.draw()
                if ok or message:
                    self.win.say(tr("{model} is ready", model=m.title) if ok else message)
            some, bin = self.half(m, tidy.remove)
            return self.cell(logo, m.title, some or facts, self.sign("download"), lambda _b: self.staying() and (tidy.Download(m, got), self.draw()), tr("{about}. Download", about=tr(m.about)), bin)
        if mine:
            return self.cell(logo, m.title, facts, self.chosen(), None, tr("{about}. In use", about=tr(m.about)))
        bin = button("", lambda: self.ask_delete(bin, m, tidy.remove), icon="bin", tip=tr("Delete {model}", model=m.title))
        return self.cell(logo, m.title, facts, self.sign("ring"), lambda _b: self.busy or (self.wait(m), tidy.use(m, self.switched(m.title))), tr("{about}. Use it", about=tr(m.about)), (bin,))

    def tidy_form(self, parent, t):
        services = [o for o in models.ONLINE if o.api]
        pick = Gtk.DropDown.new_from_strings([o.title for o in services])
        pick.set_selected(next((i for i, o in enumerate(services) if o.id == t.get("service")), 0))
        model = self.win.field(t["model"] if t["kind"] == "online" else "", tr("A small, fast one"), tr("Model"))
        key = Gtk.PasswordEntry(show_peek_icon=True, hexpand=True)
        key.add_css_class("field")

        def hint(*_):
            key.set_text("")  # typed for the company chosen before
            key.props.placeholder_text = tr("Saved. Paste a new one to replace it") if models.has_key(services[pick.get_selected()]) else tr("Paste your key")
        pick.connect("notify::selected", hint)
        hint()

        def go():
            o, k, m = services[pick.get_selected()], key.get_text().strip(), model.get_text().strip()
            if not m or not (k or models.has_key(o)):
                (model if not m else key).grab_focus()
                return
            p.popdown()
            self.wait("tidy")
            models.use_tidy_online(o, k, m, tidy.choose, self.switched(f"{o.title}, {m}"))
        p = self.win.pop(parent, box(label(tr("Company"), "sub", "small"), pick, label(tr("Model, as the company writes it"), "sub", "small", margin_top=8), model,
                                     label(tr("Key"), "sub", "small", margin_top=8), key, box(button(tr("Try it and use it"), go, "btn", "solid", hexpand=True), margin_top=12),
                                     vertical=True, gap=5, classes=("form",), width_request=340))
        for e in (model, key):
            e.connect("activate", lambda *_: go())
        model.grab_focus()
