"""Models: what turns the voice into text, on this computer or online, and what tidies it."""
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, Pango  # noqa: E402

import languages  # noqa: E402
import models  # noqa: E402
import store  # noqa: E402
import tidy  # noqa: E402
from draw import Computer, Icon, Logo, Memory, Ring, Tabs  # noqa: E402
from parts import box, button, empty, info, label  # noqa: E402


class ModelsPage(Gtk.Box):
    TABS = (("here", "This computer", "chip"), ("online", "Online", "globe"), ("tidy", "Tidying", "broom"))

    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win, self.pc, self.busy, self.ollama, self.memory = win, None, None, [], None
        self.tabs = Tabs(self.TABS, lambda _key: self.draw())
        self.body = box(vertical=True)
        self.append(label("Models", "h1"))
        self.append(self.tabs)
        self.append(self.body)
        self.tabs.set_margin_top(18)

    def fill(self):
        """Draws at once with what is known, and again when the slower facts are in."""
        self.draw()

        def look():
            self.pc = self.pc or models.computer()
            self.memory = models.memory(self.pc)
            self.ollama = models.ollama_models()
            return True, ""
        models.background(look, lambda *_: self.draw())

    def draw(self):
        empty(self.body)
        for d in models.Download.active.values():
            d.listeners.clear()
        getattr(self, "draw_" + self.tabs.key)(*languages.current())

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

    def sign(self, icon):
        return Icon(icon, 22)

    def chosen(self):
        return box(Icon("check", 17), classes=("chosen",), valign=Gtk.Align.CENTER)

    # ---- on this computer

    def draw_here(self, kind, now):
        self.body.append(self.hero(kind, now))
        code = store.language()
        best = self.pc and languages.best(code, self.pc)
        self.grid(self.local(m, now, m is best) for m in sorted(languages.speakers(code), key=lambda m: m is not best))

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
            for icon, size, tip in (("mic", mem["speech"], "Speech"), ("broom", mem["tidy"], "Tidying")):
                if size:
                    legend.append(box(Icon(icon, 17), label(models.size(size), "strong"), gap=6, tooltip_text=tip))
            legend.append(box(hexpand=True))
            legend.append(label(f"{models.size(mem['total'] - mem['used'])} free", "strong"))
            tile.append(legend)
        return tile

    def local(self, m, now, best):
        facts = [self.fact("globe", "EN" if m.speaks == {"en"} else str(len(m.speaks)))]
        facts.append(self.fact("disk", models.size(m.size)))
        if best:
            facts.insert(0, label("Best fit", "tag"))
        logo, d = Logo(m.logo, m.title), models.Download.active.get(m.name)
        if d:
            ring = Ring(d.part)
            d.listeners.append(ring.set)
            return self.cell(logo, m.title, facts, ring, lambda _b: d.stop(), "Stop the download")
        if self.busy is m:
            return self.cell(logo, m.title, facts, Gtk.Spinner(spinning=True), None, "Switching")
        if not m.installed:
            return self.cell(logo, m.title, facts, self.sign("download"), lambda _b: self.download(m), f"{m.about}. Download")
        if m is now:
            return self.cell(logo, m.title, facts, self.chosen(), None, f"{m.about}. In use")
        bin = button("", lambda: self.ask_delete(bin, m), icon="bin", tip=f"Delete {m.title}")
        return self.cell(logo, m.title, facts, self.sign("ring"), lambda _b: self.busy or (self.wait(m), languages.use(m, self.switched(m.title))),
                         f"{m.about}. Use it", () if languages.used(m) else (bin,))

    # ---- online

    def draw_online(self, kind, now):
        first = store.pair()[0]
        if store.language() != first:
            self.body.append(label(f"An online service can be used for your first language, {languages.name(first)}.", "sub", wrap=True, margin_top=20))
            return
        self.body.append(box(Icon("mic", 20), Icon("globe", 20), label("Your voice goes to the company you pick.", hexpand=True),
                             info("They may charge you. Your key stays in a private file on this computer, and Wordkeep always shows “Online” while you use one."),
                             gap=10, classes=("sub",), margin_top=20))
        cells = []
        for o in models.ONLINE:
            logo = Icon("server", 24) if o.id == "custom" else Logo(o.id, o.title)
            if self.busy is o:
                state, tip = Gtk.Spinner(spinning=True), "Trying it"
            elif o is now:
                state, tip = self.chosen(), "In use. Change it"
            elif models.has_key(o):
                state, tip = self.sign("ring"), "Use it"
            else:
                state, tip = self.sign("key"), "Set up" if o.id == "custom" else "Add your key"
            cells.append(self.cell(logo, o.title, [label(o.about, "sub", "small", ellipsize=Pango.EllipsizeMode.END, max_width_chars=16)], state,
                                   lambda b, o=o: self.busy or self.online_form(b, o), tip))
        self.grid(cells)

    def wait(self, what):
        """Nothing else can be switched while one switch is being tried."""
        self.busy = what
        self.draw()

    def switched(self, title):
        def done(ok, message):
            self.busy = None
            self.draw()
            self.win.show_model()
            self.win.say(f"{title} is in use" if ok else message)
        return done

    def download(self, m):
        def done(ok, message):
            self.draw()
            if ok or message:
                self.win.say(f"{m.title} is ready" if ok else message)
        models.Download(m, done)
        self.draw()

    def ask_delete(self, parent, m, remove=models.remove):
        def yes():
            p.popdown()
            remove(m)
            self.draw()
        p = self.win.pop(parent, box(label(f"Delete {m.title}? You can download it again.", wrap=True, max_width_chars=28),
                                     button(f"Delete, frees {models.size(m.size)}", yes, "btn", "bad"), vertical=True, gap=14, classes=("form",)))

    def online_form(self, parent, o):
        has, c = models.has_key(o), store.config()
        part = c.get("whisper" if o.preset or o.id == "custom" else o.id, {})
        mine = models.current(c)[1] is o
        key = Gtk.PasswordEntry(placeholder_text="Saved. Paste a new one to replace it" if has else "Paste your key", show_peek_icon=True, hexpand=True)
        key.add_css_class("field")
        key.update_property([Gtk.AccessibleProperty.LABEL], [f"{o.title} key"])
        model = self.win.field((part.get("remote_model" if o.preset or o.id == "custom" else "model") or "") if mine else "", o.model or "The usual one", "Model")
        address = self.win.field(part.get("remote_endpoint", "") if mine and o.id == "custom" else "", "https://…/v1", "Address")
        rows = []
        if o.id == "custom":
            rows += [label("Address", "sub", "small"), address]
        rows += [label("Key, if it needs one" if o.id == "custom" else "Key", "sub", "small", margin_top=8 if rows else 0), key]
        if o.model is not None:
            rows += [label("Model", "sub", "small", margin_top=8), model]

        def go():
            if not (has or key.get_text().strip() or o.id == "custom"):
                key.grab_focus()
                return
            typed = key.get_text().strip(), model.get_text().strip(), address.get_text().strip()
            p.popdown()
            self.wait(o)
            models.use_online(o, *typed, self.switched(o.title))
        last = box(button("Try it and use it", go, "btn", "solid", hexpand=True), gap=8, margin_top=12)
        if has and not mine:
            last.append(button("Forget key", lambda: (p.popdown(), models.forget_key(o, lambda ok, why: (self.draw(), self.win.say("Key deleted" if ok else why)))), "btn", "bad"))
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
        said.set_markup('So <s>um</s> I asked <s>cloud code</s> <span background="#FFD61F" foreground="#1C1600"> Claude Code </span> to fix the <s>the</s> tests')
        self.body.append(box(said, info("It drops “um” and stutters and fixes names. It can never reword you, whatever model you choose: Wordkeep checks every word."),
                             gap=12, margin_top=26, margin_bottom=6))

        def pick(logo, title, facts, mine, choice, tip):
            return self.cell(logo, title, facts, self.chosen() if mine else self.sign("ring"), None if mine else lambda _b: use(choice, title), "In use" if mine else tip)
        cells = [pick(Icon("broom", 24), "Simple rules", [self.fact("bolt", "Instant")], kind == "rules", {"kind": "rules"}, "No model. Fixes the names you taught it")]
        best = self.pc and tidy.best(self.pc)
        cells += [self.own(m, kind == "own" and t["model"] == m.name, m is best) for m in tidy.MODELS]
        found = self.ollama or ([(t["model"], 0)] if kind == "ollama" else [])
        for name, size in found:
            title = name.removesuffix(":latest")
            logo = next((k for k in ("qwen", "mistral", "cohere") if name.startswith(k)), "ollama")
            facts = [self.fact("disk", models.size(size)), label("Ollama", "sub", "small")] if size else [label("Ollama is not running", "sub", "small")]
            cells.append(pick(Logo(logo, title), title, facts, kind == "ollama" and t["model"] == name, {"kind": "ollama", "model": name}, "On this computer, with Ollama"))
        mine = kind == "online"
        state = Gtk.Spinner(spinning=True) if self.busy == "tidy" else self.chosen() if mine else self.sign("key")
        service = next((o.title for o in models.ONLINE if o.id == t.get("service")), "")
        cells.append(self.cell(Logo(t["service"], service) if mine else Icon("globe", 24), t["model"] if mine else "Online", [
            label(service if mine else "Your text is sent there", "sub", "small", ellipsize=Pango.EllipsizeMode.END, max_width_chars=22)], state,
            lambda b: self.busy or self.tidy_form(b, t), "In use. Change it" if mine else "Groq, OpenAI, Mistral or Together AI, with your own key"))
        self.grid(cells)

    def own(self, m, mine, best):
        """A clean-up model Wordkeep runs itself."""
        logo, d = Logo(m.logo, m.title), models.Download.active.get(m.name)
        facts = ([label("Best fit", "tag")] if best else []) + [self.fact("disk", models.size(m.size))]
        if d:
            ring = Ring(d.part)
            d.listeners.append(ring.set)
            return self.cell(logo, m.title, facts, ring, lambda _b: d.stop(), "Stop the download")
        if self.busy is m:
            return self.cell(logo, m.title, facts, Gtk.Spinner(spinning=True), None, "Starting")
        if not m.installed or not tidy.PROGRAM.exists():
            def got(ok, message):
                self.draw()
                if ok or message:
                    self.win.say(f"{m.title} is ready" if ok else message)
            return self.cell(logo, m.title, facts, self.sign("download"), lambda _b: (tidy.Download(m, got), self.draw()), f"{m.about}. Download")
        if mine:
            return self.cell(logo, m.title, facts, self.chosen(), None, f"{m.about}. In use")
        bin = button("", lambda: self.ask_delete(bin, m, tidy.remove), icon="bin", tip=f"Delete {m.title}")
        return self.cell(logo, m.title, facts, self.sign("ring"), lambda _b: self.busy or (self.wait(m), tidy.use(m, self.switched(m.title))), f"{m.about}. Use it", (bin,))

    def tidy_form(self, parent, t):
        services = [o for o in models.ONLINE if o.api]
        pick = Gtk.DropDown.new_from_strings([o.title for o in services])
        pick.set_selected(next((i for i, o in enumerate(services) if o.id == t.get("service")), 0))
        model = self.win.field(t["model"] if t["kind"] == "online" else "", "A small, fast one", "Model")
        key = Gtk.PasswordEntry(show_peek_icon=True, hexpand=True)
        key.add_css_class("field")

        def hint(*_):
            key.props.placeholder_text = "Saved. Paste a new one to replace it" if models.has_key(services[pick.get_selected()]) else "Paste your key"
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
        p = self.win.pop(parent, box(label("Company", "sub", "small"), pick, label("Model, as the company writes it", "sub", "small", margin_top=8), model,
                                     label("Key", "sub", "small", margin_top=8), key, box(button("Try it and use it", go, "btn", "solid", hexpand=True), margin_top=12),
                                     vertical=True, gap=5, classes=("form",), width_request=340))
        for e in (model, key):
            e.connect("activate", lambda *_: go())
        model.grab_focus()
