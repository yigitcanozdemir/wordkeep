"""Models: what turns the voice into text, on this computer or online, and what tidies it."""
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, Pango  # noqa: E402

import models  # noqa: E402
import store  # noqa: E402
from parts import box, button, empty, label  # noqa: E402


class ModelsPage(Gtk.Box):
    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win, self.pc, self.busy, self.ollama = win, None, None, []

    def fill(self):
        """Draws at once with what is known, and again when the slower facts are in."""
        self.draw()
        if self.pc is None or not self.ollama:
            def look():
                self.pc = self.pc or models.computer()
                self.ollama = models.ollama_models()
                return True, ""
            models.background(look, lambda *_: self.draw())

    def draw(self):
        empty(self)
        for d in models.Download.active.values():
            d.listeners.clear()
        kind, now = models.current()
        self.append(label("Models", "h1"))
        title = now if kind == "other" else now.title
        place = models.where()
        self.append(label(f"{title} turns your voice into text" + (
            f". Your voice is sent to {'that server' if now.id == 'custom' else title}." if kind == "online" else
            f", on your {place}." if place else ", on this computer."), "lead", wrap=True, margin_top=12))

        self.head("On this computer", self.pc and " · ".join(filter(None, (
            self.pc["gpu"] or "No graphics card found", self.pc["vram"] and f"{self.pc['vram'] / 2**30:.0f} GB",
            f"{self.pc['cores']} processor threads", f"{self.pc['ram'] / 2**30:.0f} GB memory"))))
        best = self.pc and models.suggested(self.pc)
        for m in sorted(models.LOCAL, key=lambda m: m.name != best):
            self.row(m.title, m.about, self.local_controls(m, now), m.name == best and "Suggested for you")

        self.head("Online, with your own key", "Your voice is sent to the company you choose, and they may charge you. "
                  "Useful on a computer that is too slow. Your key stays in a private file on this computer.")
        for o in models.ONLINE:
            self.row(o.title, o.about, self.online_controls(o, now))

        self.head("Tidying", "Drops “um” and fixes names. Whatever you choose, it can never reword you: Wordkeep checks every word.")
        self.tidying()

    def head(self, text, about=None):
        self.append(label(text, "h2", margin_top=40, margin_bottom=2 if about else 6))
        if about:
            self.append(label(about, "sub", wrap=True, margin_bottom=10))
        self.first = True

    def row(self, title, about, controls, tag=None):
        name = box(label(title, "strong", ellipsize=Pango.EllipsizeMode.END), gap=10)
        if tag:
            name.append(label(tag, "tag"))
        texts = box(name, vertical=True, gap=2, hexpand=True, valign=Gtk.Align.CENTER, margin_top=11, margin_bottom=11)
        if about:
            texts.append(label(about, "sub", "small", wrap=True))
        self.append(box(texts, *controls, gap=8, classes=("setrow", "first") if self.first else ("setrow",)))
        self.first = False

    def in_use(self):
        return label("In use", "strong", "inuse")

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

    # ---- on this computer

    def local_controls(self, m, now):
        d = models.Download.active.get(m.name)
        if d:
            share = label("", "strong", "num")

            def tell(part):
                share.set_text(f"{part:.0%} of {models.size(m.size)}")
            tell(d.part)
            d.listeners.append(tell)
            return [share, button("Stop", d.stop, "btn")]
        if self.busy is m:
            return [label("Switching…", "sub")]
        if not m.installed:
            return [button(f"Download {models.size(m.size)}", lambda: self.download(m), "btn")]
        if m is now:
            return [self.in_use()]
        bin = button("", lambda: self.ask_delete(bin, m), icon="bin", tip=f"Delete {m.title}")
        return [bin, button("Use", lambda: (self.wait(m), models.use_local(m, self.switched(m.title))), "btn", sensitive=not self.busy)]

    def download(self, m):
        def done(ok, message):
            self.draw()
            if ok or message:
                self.win.say(f"{m.title} is ready" if ok else message)
        models.Download(m, done)
        self.draw()

    def ask_delete(self, parent, m):
        def yes():
            p.popdown()
            models.remove(m)
            self.draw()
        p = self.win.pop(parent, box(label(f"Delete {m.title}? You can download it again.", wrap=True, max_width_chars=28),
                                     button(f"Delete, frees {models.size(m.size)}", yes, "btn", "bad"), vertical=True, gap=14, classes=("form",)))

    # ---- online

    def online_controls(self, o, now):
        if self.busy is o:
            return [label("Trying it…", "sub")]
        has = models.has_key(o)
        if o is now:
            more = button("Change", lambda: self.online_form(more, o), "btn", sensitive=not self.busy)
            return [self.in_use(), more]
        use = button("Use" if has else "Set up" if o.id == "custom" else "Add key", lambda: self.online_form(use, o), "btn", sensitive=not self.busy)
        return [use]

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

    def tidying(self):
        t = models.tidy()
        kind = t["kind"]

        def use(choice, title):
            store.set_pref("cleanup", choice)
            self.draw()
            self.win.say(f"{title} is in use")
        rules = [self.in_use()] if kind == "rules" else [button("Use", lambda: use({"kind": "rules"}, "Simple rules"), "btn")]
        self.row("Simple rules", "No model. Instant, and fixes the names you taught it", rules)
        for name, size in self.ollama:
            mine = kind == "ollama" and t["model"] == name
            title = name.removesuffix(":latest")
            self.row(title, f"On this computer, with Ollama. {models.size(size)}",
                     [self.in_use()] if mine else [button("Use", lambda name=name, title=title: use({"kind": "ollama", "model": name}, title), "btn")])
        if kind == "ollama" and t["model"] not in dict(self.ollama):
            self.row(t["model"], "Chosen, but Ollama does not have it or is not running", [])
        mine = kind == "online"
        if self.busy == "tidy":
            controls = [label("Trying it…", "sub")]
        else:
            b = button("Change" if mine else "Set up", lambda: self.tidy_form(b, t), "btn", sensitive=not self.busy)
            controls = [self.in_use(), b] if mine else [b]
        service = next((o.title for o in models.ONLINE if o.id == t.get("service")), "")
        self.row(f"{service}, {t['model']}" if mine else "An online model", "Your text is sent there. " + (
            "Uses the key above" if mine else "Groq, OpenAI, Mistral or Together AI, with your own key"), controls)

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
            models.use_tidy_online(o, k, m, self.switched(f"{o.title}, {m}"))
        p = self.win.pop(parent, box(label("Company", "sub", "small"), pick, label("Model, as the company writes it", "sub", "small", margin_top=8), model,
                                     label("Key", "sub", "small", margin_top=8), key, box(button("Try it and use it", go, "btn", "solid", hexpand=True), margin_top=12),
                                     vertical=True, gap=5, classes=("form",), width_request=340))
        for e in (model, key):
            e.connect("activate", lambda *_: go())
        model.grab_focus()
