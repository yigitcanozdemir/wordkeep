#!/usr/bin/python3
"""Wordkeep: dictations, names and settings in one window."""
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import keep  # noqa: E402
import store  # noqa: E402
import tidy  # noqa: E402
import models  # noqa: E402
import guess  # noqa: E402
import learn  # noqa: E402
import start  # noqa: E402
from draw import DayStrip, Icon, Logo, Mark, Tabs, Voice  # noqa: E402
import languages  # noqa: E402
from languages_page import Languages  # noqa: E402
from models_page import ModelsPage  # noqa: E402
from again import Again  # noqa: E402
from mic_test import MicTest  # noqa: E402
from read_page import ReadPage  # noqa: E402
from welcome_page import WelcomePage  # noqa: E402
from parts import Words, box, button, empty, esc, info, label  # noqa: E402
import words as own_words  # noqa: E402
from words import count, number, tr  # noqa: E402

PAGE = 60
WEEKDAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
MONTHS = "January February March April May June July August September October November December".split()


def day_name(day):
    ago = (dt.date.today() - day).days
    if ago in (0, 1):
        return tr(("Today", "Yesterday")[ago])
    return tr(WEEKDAYS[day.weekday()]) if ago < 7 else f"{day.day} {tr(MONTHS[day.month - 1])}"


def full_day(day):
    return tr("{weekday} {day} {month}", weekday=tr(WEEKDAYS[day.weekday()]), day=day.day, month=tr(MONTHS[day.month - 1]))


def spoken(seconds):
    m, s = divmod(round(seconds), 60)
    return tr("{m} min {s} s", m=m, s=s) if m and s else tr("{m} min", m=m) if m else tr("{s} s", s=s)


class Tile(Gtk.Box):
    """The one block of colour: the last dictation at rest, your voice while you talk."""

    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win, self.bridge, self.timer, self.last, self.mode = win, None, 0, None, None
        self.anywhere = label(tr("in any app"), "small")
        self.add_css_class("tile")
        self.set_vexpand(False)  # its words may fill the tile, but the tile does not fill an empty page
        self.top = label("", "strong", ellipsize=Pango.EllipsizeMode.END)
        self.words = label("", "words", wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, lines=3,
                           ellipsize=Pango.EllipsizeMode.END, vexpand=True, valign=Gtk.Align.START)
        self.clock = label("0:00", "clock", width_chars=4)
        self.voice = Voice()
        self.voice.set_valign(Gtk.Align.CENTER)
        self.live = box(self.clock, self.voice, gap=30, vexpand=True)
        self.buttons = box(gap=10)
        for w in (self.top, self.words, self.live, self.buttons):
            self.append(w)
        self.words.set_margin_top(10)
        self.live.set_margin_top(12)
        self.buttons.set_margin_top(20)
        self.set_size_request(-1, 214)
        store.RUN.mkdir(mode=0o700, exist_ok=True)
        self.watch = store.watch(store.RUN / "state", self.refresh)

    def set_last(self, dictation):
        self.last = dictation
        self.mode = None
        self.refresh()

    def refresh(self):
        s = store.state()
        mode = {"recording": "live", "streaming": "live", "idle": "rest", "off": "off", "stopped": "off"}.get(s, "write")
        if mode == self.mode:
            return
        before, self.mode = self.mode, mode
        for c in ("rest", "live", "write", "off"):
            (self.add_css_class if c == mode else self.remove_css_class)(c)
        self.live.set_visible(mode == "live")
        self.words.set_visible(mode != "live")
        empty(self.buttons)
        (self.listen if mode == "live" else self.quiet)()
        getattr(self, "show_" + mode)()
        if before == "write" and mode == "rest":
            GLib.timeout_add(250, lambda: self.win.reload() and False)

    def show_rest(self):
        keys = self.win.keycaps()
        go = button(tr("Dictate"), lambda: store.run([store.VOXTYPE, *store.talk("start"), "--clipboard"]), "btn", "solid",
                    icon="mic", tip=tr("Starts here and copies the text when you stop"))
        self.buttons.append(go)
        if self.last:
            self.top.set_text(f"{day_name(self.last.day)}, {self.last.start:%H:%M}")
            self.words.set_text(self.last.text)
            self.buttons.append(button(tr("Copy"), lambda: self.win.copy(self.last.text), icon="copy"))
        else:
            self.top.set_text(tr("Ready"))
            self.words.set_text(tr("Click where you want text, press the keys, talk."))
        self.buttons.append(box(hexpand=True))
        self.anywhere = label(tr("in any app"), "small", visible=self.anywhere.get_visible())
        self.buttons.append(box(keys, self.anywhere, gap=10, valign=Gtk.Align.CENTER))

    def show_live(self):
        self.top.set_text(tr("Listening"))
        self.buttons.append(button(tr("Stop"), lambda: store.run([store.VOXTYPE, "record", "stop"]), "btn", "solid", icon="stop"))
        self.buttons.append(button(tr("Cancel"), lambda: store.run([store.VOXTYPE, "record", "cancel"])))

    def show_write(self):
        self.top.set_text(tr("Writing"))
        self.words.set_text(tr("Turning your voice into text."))
        self.buttons.append(button(tr("Cancel"), lambda: store.run([store.VOXTYPE, "record", "cancel"])))

    def show_off(self):
        self.top.set_text(tr("Not running"))
        self.words.set_text(tr("Dictation is switched off."))
        self.buttons.append(button(tr("Start it"), lambda: store.run(["systemctl", "--user", "start", store.SERVICE]), "btn", "solid"))

    def listen(self):
        self.voice.clear()
        try:
            started = json.loads((store.RUN / "recording.json").read_text())["started_at_ms"] / 1000
        except (OSError, ValueError, KeyError):
            started = GLib.get_real_time() / 1e6

        def tick():
            s = max(0, int(GLib.get_real_time() / 1e6 - started))
            self.clock.set_text(f"{s // 60}:{s % 60:02d}")
            return True
        tick()
        self.timer = GLib.timeout_add(250, tick)
        if not Path(store.BRIDGE).exists():
            return
        self.bridge = Gio.Subprocess.new([store.BRIDGE], Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        self.cancel = Gio.Cancellable()
        lines, peak, last = Gio.DataInputStream.new(self.bridge.get_stdout_pipe()), [0.0], [0]

        def got(stream, result):
            try:
                line, _ = stream.read_line_finish_utf8(result)
                if line is None:
                    return
                peak[0] = max(peak[0], abs(json.loads(line).get("peak") or 0))
            except GLib.Error:
                return
            except ValueError:
                pass
            now = GLib.get_monotonic_time()
            if now - last[0] > 55000:
                self.voice.add(min(1, peak[0] ** .5 * 1.25))
                peak[0], last[0] = 0.0, now
            stream.read_line_async(GLib.PRIORITY_DEFAULT, self.cancel, got)
        lines.read_line_async(GLib.PRIORITY_DEFAULT, self.cancel, got)

    def quiet(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        if self.bridge:
            self.cancel.cancel()
            self.bridge.force_exit()
            self.bridge = None


class Entry(Gtk.Box):
    """One dictation: when, what it says, and what can be done with it."""

    def __init__(self, win, d, first):
        super().__init__(spacing=16)
        self.win, self.d = win, d
        self.add_css_class("entry")
        if first:
            self.add_css_class("first")
        self.append(label(f"{d.start:%H:%M}", "sub", "num", "small", valign=Gtk.Align.START, width_request=42, margin_top=3))
        body = box(vertical=True, gap=5, hexpand=True)
        self.text = label("", "said", wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, selectable=bool(d.text), focusable=False)
        body.append(self.text)
        if d.text:
            self.text.set_markup(win.marked(d))
            self.text.connect("activate-link", self.open_name)
            if len(d.text) > 700:
                self.text.set_lines(7)
                self.text.set_ellipsize(Pango.EllipsizeMode.END)
                more = button(tr("Show all"), lambda: None, "icon", halign=Gtk.Align.START)
                more.connect("clicked", lambda b: (self.text.set_lines(-1), self.text.set_ellipsize(Pango.EllipsizeMode.NONE), b.set_visible(False)))
                body.append(more)
        else:
            self.text.set_text(tr("Nothing heard") if d.outcome in ("empty", "no_speech") else tr("This one failed"))
            self.text.add_css_class("sub")
        if d.copied_only and d.text:
            body.append(label(tr("Copied, not pasted"), "sub", "small"))
        self.body = body
        self.append(body)
        tools = box(classes=("tools",), valign=Gtk.Align.START)
        self.teach_button = button("", self.teach, icon="teach", tip=tr("Teach a name"))
        if store.recording(d):
            self.again = button("", lambda: win.pop(self.again, Again(win, d)), icon="play", tip=tr("Listen, or write it again"))
            tools.append(self.again)
        if d.text:
            tools.append(self.teach_button)
            tools.append(button("", lambda: win.copy(d.text), icon="copy", tip=tr("Copy")))
        tools.append(button("", lambda: win.delete(self), icon="bin", tip=tr("Delete")))
        self.append(tools)
        # The label keeps its own mouse handling, so this only listens for the end of a selection.
        mouse = Gtk.EventControllerLegacy(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        mouse.connect("event", self.on_mouse)
        self.add_controller(mouse)

    def selected(self):
        found = self.text.get_selection_bounds()
        yes, a, b = found if len(found) == 3 else (bool(found), *found) if found else (False, 0, 0)
        return self.text.get_text()[a:b].strip() if yes else ""

    def on_mouse(self, controller, _event):
        event = controller.get_current_event()  # the signal's own argument arrives empty in Python
        if event and event.get_event_type() == Gdk.EventType.BUTTON_RELEASE and event.get_button() == 1:
            GLib.timeout_add(60, self.after_selection)
        return False

    def after_selection(self):
        if 0 < len(self.selected().split()) <= 4 and not self.win.popover:
            self.teach()
        return False

    def teach(self, name="", heard=None):
        self.win.teach(self.teach_button, self.d, heard if heard is not None else self.selected(), name)

    def offer(self, start, end, name):
        """A quiet question under the words. Nothing changes until they answer."""
        heard = " ".join(self.d.text[start:end].split())
        ask = label("", "sub", ellipsize=Pango.EllipsizeMode.END)
        ask.set_markup(esc(tr("“{heard}”: did you mean {name}?", heard=heard, name="§§")).replace("§§", f"<b>{esc(name)}</b>"))
        self.body.append(box(ask, button(tr("Yes"), lambda: self.win.answer(self.d, start, end, name, True), "btn"),
                             button(tr("No"), lambda: self.win.answer(self.d, start, end, name, False), "btn"), gap=8, margin_top=4))

    def open_name(self, _label, uri):
        self.win.go("names")
        self.win.find_name(uri.removeprefix("name:"))
        return True


class Window(Adw.ApplicationWindow):
    def __init__(self, app, page="history"):
        super().__init__(application=app, title="Wordkeep", default_width=1080, default_height=780, width_request=620, height_request=460)
        self.add_css_class("vx")
        self.popover, self.day, self.shown, self.gone, self.query = None, None, PAGE, {}, ""
        self.all, self.known, self.mics = [], store.names(), []
        self.closed, self.ready, self.looked = False, None, time.monotonic()
        self.asked, self.offers, self.told_guess = None, (None, {}), False
        self.sounds = {f.name for f in keep.FOLDER.glob("*.flac")}
        self.packed = False  # days older than a week are read a moment later
        self.nav = {}
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=140, vexpand=True, hexpand=True,
                               hhomogeneous=False)  # a page that is not shown never makes a narrow window too wide
        self.tile = Tile(self)
        self.stack.add_named(self.history_page(), "history")
        self.stack.add_named(self.names_page(), "names")
        self.settings_tabs = Tabs([(key, tr(text), icon) for key, text, icon in self.SETTINGS],
                                  lambda _key: self.fill_settings())
        self.settings_tabs.set_margin_top(18)
        self.settings_body = box(vertical=True, margin_top=14)
        self.settings_scroll = self.scroll(box(label(tr("Settings"), "h1"), self.settings_tabs, self.settings_body, vertical=True))
        self.stack.add_named(self.settings_scroll, "settings")
        self.models_page = ModelsPage(self)
        self.stack.add_named(self.scroll(self.models_page), "models")
        self.read_page = ReadPage(self)
        self.stack.add_named(self.scroll(self.read_page), "read")
        self.welcome_page = WelcomePage(self)
        self.stack.add_named(self.scroll(self.welcome_page), "welcome")
        self.small_nav = box(*(self.nav_button(k, tr(t), i, short=True) for k, t, i in self.PAGES), gap=4, visible=False)
        self.small_online = box(Icon("globe", 18), label(tr("Online"), "small"), gap=5, classes=("sub",), margin_end=8, visible=False, valign=Gtk.Align.CENTER)
        bar = box(self.small_nav, box(hexpand=True), self.small_online, Gtk.WindowControls(side=Gtk.PackType.END), margin_start=12, margin_end=10, margin_top=8)
        self.bar_note = box(Icon("bar", 22), label(tr("Log out once, and a small bar shows when Wordkeep is listening"), wrap=True, hexpand=True),
                            button(tr("Log out"), lambda: store.log_out(lambda: self.say(tr("Log out from the menu of your system"))), "btn"),
                            gap=14, margin_start=28, margin_end=28, margin_top=6, margin_bottom=6, visible=False)
        sheet = box(Gtk.WindowHandle(child=bar), self.bar_note, self.stack, vertical=True, hexpand=True, overflow=Gtk.Overflow.HIDDEN, classes=("sheet",))
        self.side = self.sidebar()
        self.toasts = Adw.ToastOverlay(child=box(self.side, sheet))
        self.set_content(self.toasts)
        narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 760px"))
        narrow.connect("apply", lambda *_: self.fold(True))
        narrow.connect("unapply", lambda *_: self.fold(False))
        self.sheet, self.narrow, self.new_here = sheet, False, False
        self.add_breakpoint(narrow)
        self.look(store.prefs().get("look") or ("black" if Adw.StyleManager.get_default().get_dark() else "white"))
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self.on_key)
        self.add_controller(keys)
        self.show_model()
        self.watches = [store.watch(store.CONFIG, self.show_model), store.watch(store.RUN / "accel.json", self.show_model), store.watch(store.HISTORY, self.reload_soon), store.watch(keep.FOLDER, self.sounds_changed), store.watch(store.TERMS, self.names_changed), store.watch(store.PREFS, self.prefs_seen)]
        self.spoken = store.language()
        self._soon = 0
        self.connect("close-request", self.on_close)
        self.reload()

        def unpacked(*_):
            self.packed = True
            self.reload()
        models.background(lambda: (store.dictations(), (True, ""))[1], unpacked)
        self.go(page)
        store.update(self.update_seen)
        self.connect("notify::is-active", self.look_for_update)
        if start.needed():
            self.welcome(True)
        else:
            self.look_for_bar()
            models.background(lambda: (keep.tidy_up(), ""), lambda ok, _why: None if ok else self.say(tr("Old recordings could not be deleted")))
            models.catch_up(lambda ok, why: None if ok else self.say(why))
            m = tidy.wanted()
            if m and m.name not in models.Download.active:  # the computer was switched off, or it failed while no window was open
                self.get_tidy(m)

    SETTINGS = (("Talking", "Talking", "mic"), ("Languages", "Languages", "globe"), ("Writing", "Writing||a tab of the settings", "teach"), ("Keeping", "History", "history"), ("App", "App", "look"))
    PAGES = (("history", "History", "history"), ("names", "Names", "names"), ("models", "Models", "models"), ("settings", "Settings", "settings"))

    # ---- frame

    def fold(self, narrow):
        """The sidebar beside the page, or its icons above it. Neither during the first start."""
        self.narrow = narrow
        self.settings_tabs.narrow(narrow)
        self.tile.anywhere.set_visible(not narrow)  # the longer words of another language do not fit beside the keys
        if self.models_page.speech:
            self.models_page.speech.narrow(narrow)
        self.side.set_visible(not narrow and not self.new_here)
        self.small_nav.set_visible(narrow and not self.new_here)
        self.small_online.set_visible(self.small_nav.get_visible() and any(self.online()))
        (self.sheet.add_css_class if narrow or self.new_here else self.sheet.remove_css_class)("alone")

    def get_tidy(self, m):
        """The clean-up model picked at the first start. Nobody waits for it: until it is here, simple rules tidy."""
        app = self.get_application()
        app.hold()  # it is downloaded and put to use also when the window is closed

        def done(ok, message):
            app.release()
            if message and not app.win:
                return  # nobody would see why, so it is still wanted and the next window tries again
            store.set_pref("wanted", None)
            if app.win:
                app.win.models_page.draw()
                if ok or message:
                    app.win.say(tr("{model} is in use", model=m.title) if ok else message)
        tidy.get(m, done)

    def welcome(self, on):
        self.new_here = on
        self.fold(self.narrow)
        self.look_for_bar()
        if on:
            self.stack.set_visible_child_name("welcome")
            self.welcome_page.open()

    def look_for_bar(self):
        """A line above every page until GNOME knows the bar, which takes one login after the installation."""
        if self.new_here:
            self.bar_note.set_visible(False)
        else:
            store.bar_waits(lambda yes: self.bar_note.set_visible(yes and not self.new_here))

    def nav_button(self, key, text, icon, short=False):
        inside = box(Icon(icon, 21), gap=12)
        if not short:
            inside.append(label(text, hexpand=True))
        b = Gtk.Button(child=inside)
        b.add_css_class("nav")
        b.set_tooltip_text(text if short else None)
        b.connect("clicked", lambda *_: self.go(key))
        self.nav.setdefault(key, []).append(b)
        return b

    def sidebar(self):
        self.days = box(vertical=True, gap=2)
        days = Gtk.ScrolledWindow(child=self.days, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        top = Gtk.WindowHandle(child=box(Mark(34), label("Wordkeep", "brand"), gap=9, margin_start=10, margin_top=14, margin_bottom=16))
        side = box(top, *(self.nav_button(key, tr(text), icon) for key, text, icon in self.PAGES), vertical=True, gap=3, width_request=232, hexpand=False,
                   margin_start=12, margin_end=12, margin_bottom=14)
        self.days_title = label(tr("Days"), "sub", "small", "strong", margin_start=12, margin_top=22, margin_bottom=6)
        side.append(self.days_title)
        side.append(days)
        self.foot = Gtk.Button()
        self.foot.add_css_class("day")
        self.foot.connect("clicked", lambda *_: self.go("models"))
        self.newer = Gtk.Button(visible=False)
        self.newer.add_css_class("nav")
        self.newer.connect("clicked", lambda *_: self.get_update())
        side.append(self.newer)
        side.append(self.foot)
        return side

    def look_for_update(self, *_):
        """Whenever the person comes back to the window: they may just have installed it."""
        if self.is_active() and time.monotonic() - self.looked > 10:
            self.looked = time.monotonic()
            store.update(self.update_seen)

    def update_seen(self, version):
        """A quiet line above the model, for as long as the system has a newer Wordkeep. Nobody is notified."""
        if version == self.ready:
            return
        self.ready = version
        if version:
            self.newer.set_child(box(Icon("refresh", 21), label(tr("Update"), hexpand=True), label(version, "sub", "small", "num"), gap=12))
            self.newer.set_tooltip_text(tr("Wordkeep {version} is ready. Opens your system’s updates", version=version))
        self.newer.set_visible(bool(version))
        if self.stack.get_visible_child_name() == "settings" and self.settings_tabs.key == "App" and not self.popover:
            self.fill_settings()

    def get_update(self):
        store.open_updates(lambda: self.say(tr("Install it with your system’s updates")))

    def online(self):
        voice, text = languages.online()
        return voice or self.read_page.online, text

    def show_model(self):
        kind, m = languages.current()
        title = m if kind == "other" else m.title
        (voice, text), place = self.online(), models.where()
        logo = Icon("server", 22) if getattr(m, "id", "") == "custom" else Logo(getattr(m, "logo", None) or getattr(m, "id", ""), title, 22)
        two = len(store.pair()) > 1
        # The name never asks for more room, so the sidebar is as wide with one language as with the other.
        name = box(label(title, "strong", ellipsize=Pango.EllipsizeMode.END, max_width_chars=1, hexpand=True), vertical=True, hexpand=True, valign=Gtk.Align.CENTER)
        if voice or text:
            name.append(box(Icon("globe", 14), label(tr("Online"), "small"), gap=5, classes=("sub",)))
        end = label(store.language().upper(), "tag", valign=Gtk.Align.CENTER) if two else box(Icon("chip", 18), classes=("sub",), visible=not (voice or text))
        self.foot.set_child(box(logo, name, end, gap=11))
        self.foot.set_tooltip_text(tr("{model}, online" if voice else "{model} on this computer, and your text is tidied online" if text else f"{{model}}, on your {place}" if place else "{model}, on this computer", model=title))
        self.small_online.set_visible(self.small_nav.get_visible() and (voice or text))

    def prefs_seen(self):
        """The keys swap the language from outside the app."""
        self.show_model()
        if self.spoken != store.language():
            self.language_changed()
            if self.stack.get_visible_child_name() == "models" and not self.models_page.busy:
                self.popover and self.popover.popdown()  # a form made for the other language
                self.models_page.draw()
            if self.stack.get_visible_child_name() == "settings":
                self.fill_settings()

    def language_changed(self):
        self.spoken = store.language()
        self.show_model()
        self.names_changed()

    def scroll(self, child):
        child.set_margin_top(18)
        child.set_margin_bottom(56)
        child.set_margin_start(32)
        child.set_margin_end(32)
        return Gtk.ScrolledWindow(child=Adw.Clamp(child=child, maximum_size=780, tightening_threshold=780), hscrollbar_policy=Gtk.PolicyType.NEVER)

    def look(self, name):
        for c in ("white", "black"):
            (self.add_css_class if c == name else self.remove_css_class)(c)
        Adw.StyleManager.get_default().set_color_scheme(
            Adw.ColorScheme.FORCE_DARK if name == "black" else Adw.ColorScheme.FORCE_LIGHT)
        self.current_look = name

    def go(self, page):
        if page == "history" and self.day:
            self.day = None
            self.fill_history()
        if page == "settings":
            self.fill_settings()
            self.find_microphones()
        if page == "models":
            self.models_page.fill()
        self.stack.set_visible_child_name(page)
        self.mark_nav()

    def find_microphones(self):
        """Asking takes up to four seconds when the sound server is stuck."""
        found = []

        def seen(*_):
            if found != self.mics:
                self.mics = found
                if self.settings_tabs.key == "Talking" and not self.popover:
                    self.fill_settings()
        models.background(lambda: (found.extend(store.microphones()), (True, ""))[1], seen)

    def mark_nav(self):
        page = self.stack.get_visible_child_name()
        for key, buttons in self.nav.items():
            for b in buttons:
                (b.add_css_class if key == ("names" if page == "read" else page) and not (key == "history" and self.day) else b.remove_css_class)("here")
        child = self.days.get_first_child()
        while child:
            (child.add_css_class if page == "history" and self.day == child.day else child.remove_css_class)("here")
            child = child.get_next_sibling()

    def on_key(self, _c, key, _code, mods):
        if mods & Gdk.ModifierType.CONTROL_MASK:
            if key == Gdk.KEY_f:
                self.go("history")
                self.search.grab_focus()
                return True
            if key in (Gdk.KEY_w, Gdk.KEY_q):
                self.close()
                return True
        return False

    def say(self, text, undo=None, then=None):
        t = Adw.Toast(title=esc(text), timeout=5 if undo else 2)
        if undo:
            t.set_button_label(tr("Undo"))
            t.connect("button-clicked", lambda *_: undo())
        if then:
            t.connect("dismissed", lambda *_: then())
        self.toasts.add_toast(t)

    def copy(self, text):
        self.get_clipboard().set(text)
        self.say(tr("Copied"))

    def keycaps(self, what=store.TALK):
        accel = store.shortcut_settings(what).get_string("binding")
        row = box(gap=5)
        if not accel:
            row.append(label(tr("Choose keys"), "key"))
        for part in re.findall(r"<(\w+)>|([^<>]+)", accel):
            text = {"Control": "Ctrl", "Primary": "Ctrl"}.get(part[0], part[0]) or part[1]
            row.append(label(text if len(text) == 1 and text.isupper() else tr(text[:1].upper() + text[1:]), "key"))
        return row

    # ---- history

    def history_page(self):
        self.date = label("", "sub", "strong")
        self.title = label("", "h1", wrap=True)
        self.lead = box(gap=22)
        self.search = Gtk.Entry(placeholder_text=tr("Find something you said"), primary_icon_name="system-search-symbolic")
        self.search.add_css_class("field")
        self.search.connect("changed", self.on_search)
        self.list = box(vertical=True)
        page = box(self.date, self.title, self.lead, self.tile, self.search, self.list, vertical=True)
        self.title.set_margin_top(6)
        self.lead.set_margin_top(12)
        self.tile.set_margin_top(26)
        self.search.set_margin_top(26)
        s = self.scroll(page)
        s.connect("edge-reached", self.more)
        return s

    def sounds_changed(self):
        """A recording that is being made changes the folder all the time. Only finished ones matter."""
        now = {f.name for f in keep.FOLDER.glob("*.flac")}
        if now != self.sounds:
            self.sounds = now
            self.reload_soon()

    def reload_soon(self):
        if not self._soon:
            self._soon = GLib.timeout_add(200, self._reload_now)

    def _reload_now(self):
        self._soon = 0
        self.reload()
        return False

    def reload(self):
        self.all = [d for d in store.dictations(self.packed) if d.id not in self.gone]
        if self.day and not any(d.day == self.day for d in self.all):
            self.day = None
        self.fill_days()
        self.fill_history()
        self.tile.set_last(next((d for d in self.all if d.text), None))

    def fill_days(self):
        empty(self.days)
        by = {}
        for d in self.all:
            by.setdefault(d.day, []).append(d)
        self.days_title.set_visible(bool(by))
        for day, items in by.items():
            marks = [((d.start.hour * 60 + d.start.minute) * 60, d.seconds) for d in items]
            row = Gtk.Button(child=box(box(label(day_name(day), hexpand=True), label(number(sum(d.words for d in items)), "sub", "num", "small")),
                                       DayStrip(marks), vertical=True, gap=7))
            row.day = day
            row.add_css_class("day")
            row.set_tooltip_text(tr("{words} in {dictations}", words=count(sum(d.words for d in items), "word"), dictations=count(len(items), "dictation")))
            row.connect("clicked", lambda _b, day=day: self.pick_day(day))
            self.days.append(row)

    def pick_day(self, day):
        self.day = None if self.day == day and self.stack.get_visible_child_name() == "history" else day
        self.shown = PAGE
        self.fill_history()
        self.stack.set_visible_child_name("history")
        self.stack.get_child_by_name("history").get_vadjustment().set_value(0)
        self.mark_nav()

    def name_at(self, words, i, j):
        """The listed name around words i to j, so 'cloud' becoming 'Claude' shows as Claude Code."""
        clean = [w.strip(" ,.!?;:").lower() for w in words]
        for name in sorted(self.known, key=lambda n: -len(n.split())):
            parts = name.lower().split()
            for k in range(max(0, j - len(parts)), i + 1):
                if clean[k:k + len(parts)] == parts:
                    return k, k + len(parts), name
        return None

    def marked(self, d):
        words, out, at = d.text.split(), [], 0
        for i, j, heard in d.fixed:
            hit = self.name_at(words, i, j)
            if not hit or hit[0] < at:
                continue
            k, end, name = hit
            out += [esc(w) for w in words[at:k]]
            shown = " ".join(words[k:end])
            tail = shown[len(shown.rstrip(" ,.!?;:")):]
            out.append(f'<a href="name:{esc(name)}" title="{esc(tr("It heard “{heard}”", heard=heard))}">{esc(shown[:len(shown) - len(tail)])}</a>{esc(tail)}')
            at = end
        return " ".join(out + [esc(w) for w in words[at:]])

    def on_search(self, entry):
        self.query, self.shown = entry.get_text().strip().lower(), PAGE
        self.fill_history(only_list=True)

    def more(self, _s, edge):
        if edge == Gtk.PositionType.BOTTOM and len(self.found) > self.shown:
            self.shown += PAGE
            self.fill_history(only_list=True)

    def fill_history(self, only_list=False):
        day = self.day or dt.date.today()
        here = [d for d in self.all if d.day == day]
        if not only_list:
            self.date.set_text(full_day(day))
            words = sum(d.words for d in here)
            when = {0: "{words} today", 1: "{words} yesterday"}.get((dt.date.today() - day).days, "{words}")
            self.title.set_text(tr(when, words=count(words, "word")) if here else tr("Nothing said yet"))
            self.summary(here)
            self.tile.set_visible(not self.day)
            self.search.set_visible(bool(self.all))
        pool = here if self.day else self.all
        self.found = [d for d in pool if self.query in d.text.lower()] if self.query else pool
        empty(self.list)
        last, rows = None, {}
        for d in self.found[:self.shown]:
            first = d.day != last
            if first and not self.day:
                self.list.append(label(day_name(d.day), "h2", margin_top=34, margin_bottom=4))
            elif first:
                self.list.append(box(height_request=14))
            last = d.day
            rows[d.id] = Entry(self, d, first)
            self.list.append(rows[d.id])
        if self.query and not self.found:
            self.list.append(label(tr("You haven’t said “{text}”.", text=self.search.get_text().strip()), "sub", margin_top=28))
        self.mark_nav()
        self.look_for_names(rows)

    def look_for_names(self, rows):
        """Under what was said today and yesterday: a word that may be one of their names. Older ones are history."""
        since = dt.date.today() - dt.timedelta(days=1)
        said = [(d.id, d.text) for d in self.all if d.day >= since and d.text and d.language in (None, "", "en", "auto")]
        if store.language() != "en" or not said or not self.known:
            return
        self.asked = asked = (tuple(said), str(self.known), tuple(sorted(store.refused())))
        known, no = dict(self.known), store.refused()

        def show(found):
            if self.asked is not asked:
                return  # History was drawn again meanwhile
            self.offers = (asked, found)
            for key, offer in found.items():
                if key in rows:
                    rows[key].offer(*offer)
        if self.offers[0] == asked:
            show(self.offers[1])
            return
        found = {}
        models.background(lambda: (found.update(guess.offers(said, known, no)), (True, ""))[1], lambda ok, _why: show(found) if ok else self.guess_failed())

    def guess_failed(self):
        """Said once: it is tried again whenever History is drawn."""
        if not self.told_guess:
            self.told_guess = True
            self.say(tr("Could not look for names that were misheard"))

    def answer(self, d, start, end, name, yes):
        """Changes these words and no others, even when the same ones stand elsewhere in the text."""
        heard = " ".join(d.text[start:end].split())
        if store.language() != "en" or name not in store.names():
            self.fill_history(only_list=True)  # the language or the names changed since it was asked
            return
        learned = False
        try:
            if yes:
                learned = store.accept(heard, name)
            else:
                store.refuse(heard, name)
        except OSError:
            self.say(tr("Could not be saved"))
        if not yes:
            self.fill_history(only_list=True)
            return

        def told(ok):
            if not ok:
                self.say(tr("The dictation in History could not be corrected"))
                return
            self.reload()
            self.say(tr("{name} learned", name=name) if learned else tr("Corrected here"))
        store.correct(d, d.text[:start] + name + d.text[end:], told)

    def summary(self, here):
        """How many, the longest, and the names it misheard and fixed."""
        empty(self.lead)
        self.lead.set_visible(bool(here))
        if not here:
            return

        def sign(icon, text, tip):
            self.lead.append(box(Icon(icon, 19), label(text, "strong"), gap=8, tooltip_text=tip))
        sign("mic", number(len(here)), count(len(here), "dictation"))
        sign("clock", spoken(max(d.seconds for d in here)), tr("The longest one"))
        fixed = []
        for d in here:
            words = d.text.split()
            for i, j, _heard in d.fixed:
                hit = self.name_at(words, i, j)
                if hit and hit[2] not in fixed:
                    fixed.append(hit[2])
        if fixed:
            names = label("", "strong", ellipsize=Pango.EllipsizeMode.END)
            names.set_markup(", ".join(f'<a href="name:{esc(n)}">{esc(n)}</a>' for n in fixed[:3]) + (f" +{len(fixed) - 3}" if len(fixed) > 3 else ""))
            names.connect("activate-link", lambda _l, uri: (self.go("names"), self.find_name(uri.removeprefix("name:"))) and True)
            self.lead.append(box(Icon("teach", 19), names, gap=8, tooltip_text=tr("Misheard, and fixed for you")))

    def delete(self, entry):
        d = entry.d
        self.gone[d.id] = d
        self.reload()

        def back():
            self.gone.pop(d.id, None)
            self.reload()

        def really():
            if self.gone.pop(d.id, None):
                app = self.get_application()
                app.hold()  # the window may close before it is really deleted

                store.forget(d, self.deleted(app))
        self.say(tr("Deleted"), undo=back, then=really)

    def deleted(self, app):
        def told(ok):
            if not ok and self.closed:  # the window is gone, so the desktop says it
                app.send_notification(None, Gio.Notification.new(tr("Could not delete it")))
            elif not ok:
                self.say(tr("Could not delete it"))
            app.release()
        return told

    def on_close(self, *_):
        app = self.get_application()
        self.closed = True
        for d in list(self.gone.values()):
            app.hold()  # the app stays until it is really deleted
            store.forget(d, self.deleted(app))
        self.gone = {}
        self.tile.quiet()
        return False

    # ---- names

    def pop(self, parent, child, position=Gtk.PositionType.BOTTOM):
        p = Gtk.Popover(child=child, has_arrow=False, position=position)
        p.set_parent(parent)
        self.popover = p

        def closed(*_):
            self.popover = None
            GLib.idle_add(lambda: p.unparent() and False)
        p.connect("closed", closed)
        p.popup()
        return p

    def field(self, text, hint, name):
        e = Gtk.Entry(text=text, placeholder_text=hint, hexpand=True)
        e.add_css_class("field")
        e.update_property([Gtk.AccessibleProperty.LABEL], [name])
        return e

    def teach(self, parent, d, heard, name=""):
        heard_field, name_field = self.field(heard, tr("What it wrote"), tr("It wrote")), self.field(name, tr("The right name"), tr("Should be"))
        what_field, what_label = self.field("", tr("a database, a colleague"), tr("What it is")), label("", "sub", "small", margin_top=8)
        note = label("", "sub", "small", wrap=True, max_width_chars=36)
        ask = box(what_label, what_field, note, vertical=True, gap=5, visible=False)
        save = button(tr("Save"), lambda: do(), "btn", "solid", hexpand=True)

        def check(*_):
            h, n = heard_field.get_text().strip(), name_field.get_text().strip()
            save.set_sensitive(bool(h and n))
            common = store.everyday(h)
            ask.set_visible(common)
            can_judge = models.judges()
            what_label.set_visible(can_judge)
            what_field.set_visible(can_judge)
            what_label.set_text(tr("What is {name}?", name=n or tr("it")))
            note.set_text("" if not common else tr("People also say “{heard}” and mean just that. It changes only where the sentence fits.", heard=h) if can_judge and what_field.get_text().strip()
                          else tr("People also say “{heard}” and mean just that. Without an answer it always becomes {name}.", heard=h, name=n or tr("this name")) if can_judge
                          else tr("“{heard}” is an everyday word. It would always become {name}. Select the word next to it too.", heard=h, name=n or tr("this name")))

        def do():
            h, n = heard_field.get_text().strip(), name_field.get_text().strip()
            if not (h and n):
                return
            first, _clean = store.teach(n, h, what_field.get_text() if what_field.get_visible() else "")
            p.popdown()
            right = store.corrected(d.text, h, first)
            if right != d.text:
                store.correct(d, right, lambda ok: self.reload() if ok else self.say(tr("The dictation in History could not be corrected")))
            self.say(tr("{name} learned", name=first))
        form = box(label(tr("It wrote"), "sub", "small"), heard_field, label(tr("Should be"), "sub", "small", margin_top=8), name_field, ask,
                   box(save, margin_top=12), vertical=True, gap=5, classes=("form",), width_request=320)
        p = self.pop(parent, form)
        for f in (heard_field, name_field, what_field):
            f.connect("changed", check)
            f.connect("activate", lambda *_: do())
        check()
        (name_field if heard else heard_field).grab_focus()
        if heard:
            heard_field.select_region(0, 0)

    def names_page(self):
        self.names_title = label("", "h1", wrap=True)
        self.new_name, self.new_heard = self.field("", tr("A name"), tr("Name")), self.field("", tr("Heard as, if you know"), tr("Heard as"))
        add = button(tr("Add"), self.add_name, "btn", "solid")
        add.set_size_request(-1, 48)
        for f in (self.new_name, self.new_heard):
            f.connect("activate", lambda *_: self.add_name())
        self.taught, self.plain = (Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=1,
                                               max_children_per_line=3, column_spacing=8, row_spacing=2) for _ in range(2))
        self.taught_title, self.plain_title = label(tr("Often misheard"), "h2", margin_top=34, margin_bottom=8), \
            label(tr("Just names"), "h2", margin_top=30, margin_bottom=8)
        page = box(box(self.names_title, info(tr("Anything that sounds close to one of these is written this way. To teach another, select the wrong word in History.")), gap=8, hexpand=True), box(self.new_name, self.new_heard, add, gap=10, margin_top=26),
                   box(button(tr("Read them aloud"), self.read_aloud, "btn", icon="mic", tip=tr("Wordkeep learns how your names sound in your voice")), margin_top=10),
                   self.taught_title, self.taught, self.plain_title, self.plain, vertical=True)
        self.fill_names()
        return self.scroll(page)

    def read_aloud(self, *names):
        self.go("read")
        self.read_page.open(names)

    def names_changed(self):
        self.known = store.names()
        self.fill_names()
        self.reload_soon()  # what History underlines and asks depends on them

    def fill_names(self):
        self.names_title.set_text(tr("{names} it knows", names=count(len(self.known), "name")))
        self.taught.remove_all()
        self.plain.remove_all()
        self.taught_title.set_visible(any(self.known.values()))
        self.plain_title.set_visible(not all(self.known.values()))
        self.word_buttons = {}
        for name in sorted(self.known, key=str.lower):
            heard = self.known[name]
            inside = box(label(name, "head", ellipsize=Pango.EllipsizeMode.END), vertical=True, gap=1, valign=Gtk.Align.START)
            if heard:
                inside.append(label(", ".join(heard), "heard", ellipsize=Pango.EllipsizeMode.END, max_width_chars=14))
                inside.set_tooltip_text(tr("Heard as {words}", words=", ".join(heard)))
            b = Gtk.Button(child=inside)
            b.add_css_class("word")
            b.connect("clicked", lambda b, n=name: self.edit_name(b, n))
            (self.taught if heard else self.plain).append(b)
            self.word_buttons[name] = b

    def find_name(self, name):
        b = self.word_buttons.get(name)
        if b:
            GLib.timeout_add(220, lambda: (b.grab_focus(), self.edit_name(b, name)) and False)

    def add_name(self):
        name = self.new_name.get_text().strip()
        if not name:
            self.new_name.grab_focus()
            return
        heard = [h.strip() for h in self.new_heard.get_text().split(",") if h.strip()]
        same = next((n for n in self.known if n.lower() == name.lower()), None)
        store.save_name(same or name, self.known.get(same, []) + heard)
        self.new_name.set_text("")
        self.new_heard.set_text("")
        self.names_changed()
        self.say(tr("{name} added", name=same or name))

    def edit_name(self, parent, name):
        name_field, add_field = self.field(name, tr("Name"), tr("Name")), self.field("", tr("Add one, then Enter"), tr("Add a word it is heard as"))
        what, fit = store.about(name)
        what_field = self.field(what, tr("a database, a colleague"), tr("What it is"))

        def save():
            new = name_field.get_text().strip()
            if new:
                heard = words.all()
                p.popdown()
                store.save_name(new, heard, old=name, what=what_field.get_text())
                self.names_changed()

        def remove():
            p.popdown()
            gone = store.remove_name(name)
            self.names_changed()
            self.say(tr("{name} removed", name=name), undo=lambda: (store.bring_back(gone), self.names_changed()))
        words = Words(self.known[name], add_field, save)
        form = box(label(tr("Name"), "sub", "small"), name_field, *((label(tr("What it is"), "sub", "small", margin_top=8), what_field) if fit else ()), label(tr("Heard as"), "sub", "small", margin_top=8), words,
                   box(button(tr("Save"), save, "btn", "solid", hexpand=True), button("", lambda: (p.popdown(), self.read_aloud(name)), "btn", icon="mic", tip=tr("Read {name} aloud", name=name)),
                       button(tr("Remove"), remove, "btn", "bad"), gap=8, margin_top=12),
                   vertical=True, gap=5, classes=("form",), width_request=340)
        p = self.pop(parent, form)
        name_field.connect("activate", lambda *_: save())
        add_field.grab_focus()
        name_field.select_region(0, 0)

    # ---- settings

    def fill_settings(self):
        c = store.config()
        page = self.settings_body
        empty(page)
        shown = [False]

        def head(tab):
            shown[0], self._first = tab == self.settings_tabs.key, True

        def row(icon, title, about, control):
            if not shown[0]:
                return
            title, about = tr(title), about and tr(about)
            name = box(Icon(icon, 22), label(title, "strong", ellipsize=Pango.EllipsizeMode.END), gap=14, hexpand=True)
            if about:
                name.append(info(about))
            control.set_valign(Gtk.Align.CENTER)
            control.update_property([Gtk.AccessibleProperty.LABEL], [title])
            page.append(box(name, control, gap=20, classes=("setrow", "first") if self._first else ("setrow",)))
            self._first = False

        def switch(on, act):
            s = Gtk.Switch(active=on)
            s.connect("notify::active", lambda s, _p: act(s.get_active()))
            return s

        def choose(options, now, act):
            values = [v for v, _t in options]
            d = Gtk.DropDown.new_from_strings([t if t in own_words.LANGUAGES.values() else tr(t) for _v, t in options])
            d.set_selected(values.index(now) if now in values else Gtk.INVALID_LIST_POSITION)
            d.connect("notify::selected", lambda d, _p: act(values[d.get_selected()]) if d.get_selected() < len(values) else None)
            return d

        def told(ok, out):
            self.say(tr("Saved") if ok else (out.splitlines() or [tr("That did not work")])[-1][:90])
            if not ok:
                self.fill_settings()  # the switch goes back to what is true

        def changing(begin):
            """Nothing else can be switched until the engine runs with it, and closing the window does not stop it."""
            if store.state() not in ("idle", "off", "stopped"):
                told(False, tr("Finish your dictation first"))
                return
            app = self.get_application()
            app.hold()
            page.set_sensitive(False)

            def done(ok, message):
                page.set_sensitive(True)
                app.release()
                told(ok, message)
            begin(done)

        def put(key):
            return lambda v: changing(lambda done: models.change({key: v}, done))

        def show_bar(on):
            if store.set_overlay(on):
                self.look_for_bar()
            else:
                told(False, "")

        def save_new(on):
            """Private means nowhere: the engine also keeps recordings that failed and text it could not paste."""
            changing(lambda done: models.change({"history.enabled": on, "audio.keep_failed_recordings": on, "output.keep_undelivered_text": on}, done))

        head("Talking")
        keys = Gtk.Button(child=self.keycaps(), tooltip_text=tr("Change the keys"))
        keys.connect("clicked", lambda b: self.change_keys(b))
        row("keyboard", "Shortcut", "Once to start, once to stop and paste", keys)
        row("mic", "Microphone", None, box(choose([(None, "The usual one"), *self.mics], store.microphone(), lambda v: changing(lambda done: models.use_microphone(v, done))),
                                           try_it := button(tr("Try it"), lambda: self.try_microphone(try_it), "btn"), gap=8))
        limit = c.get("audio", {}).get("max_duration_secs", 60)
        row("clock", "Longest dictation", "It stops by itself after this",
            choose([(300, "5 minutes"), (900, "15 minutes"), (1800, "30 minutes"), (3600, "1 hour")], limit, put("audio.max_duration_secs")))
        row("bar", "Show the bar while I talk", "At the bottom of the screen, over any app", switch(store.overlay_on(), show_bar))

        head("Languages")
        if shown[0]:
            page.append(Languages(self))

        head("Writing")
        tidy = bool(c.get("output", {}).get("post_process", {}).get("command"))
        row("broom", "Tidy what I say", "Drops “um” and stutters, fixes names. Never rewords you", switch(
            tidy, lambda on: changing(lambda done: languages.tidying(on, done))))
        row("clipboard", "Give my clipboard back", "What you had copied returns after the paste", switch(
            c.get("output", {}).get("restore_clipboard", False), put("output.restore_clipboard")))

        head("Keeping")
        h = c.get("history", {})
        row("calendar", "Keep dictations for", "Only on this computer", choose(
            [(7, "7 days"), (30, "30 days"), (90, "90 days"), (0, "Ever")], h.get("retention_days", 30), put("history.retention_days")))
        row("keep", "Save new dictations", "Turn off before saying something private", switch(h.get("enabled", False), save_new))
        row("mic", "Keep the recordings", "The last one could not be kept" if keep.TROUBLE.exists() else "For 7 days, to listen or write again. Off deletes them", switch(
            models.keeps_recordings(c), lambda on: changing(lambda done: models.keep_recordings(on, done))))
        clear = button(tr("Delete all"), lambda: self.clear_all(clear), "btn", "bad")
        row("bin", "Everything saved so far", count(len(self.all), "dictation"), clear)

        head("App")
        row("globe", "Language of the app", "What you speak is under Languages", choose(
            [(None, "Same as the computer"), *own_words.LANGUAGES.items()], own_words.chosen(), self.get_application().speak))
        looks = box(gap=6)
        for name, text in (("white", tr("White")), ("black", tr("Black"))):
            b = Gtk.Button(child=box(classes=(name[0],)), tooltip_text=text, hexpand=False)
            b.add_css_class("swatch")
            if name == self.current_look:
                b.add_css_class("here")
            b.connect("clicked", lambda b, n=name: self.pick_look(b, n))
            looks.append(b)
        row("look", "Look", None, looks)
        auto = switch(False, lambda on: None)
        row("power", "Start when I log in", None, auto)

        def ready(ok, out):
            auto.set_active(out == "enabled")
            auto.connect("notify::active", lambda s, _p: store.run(["systemctl", "--user", "enable" if s.get_active() else "disable", store.SERVICE], told))
        if shown[0]:
            store.run(["systemctl", "--user", "is-enabled", store.SERVICE], ready)
        row("chip", "Free memory when not in use", "Models load again while you talk. With some, your text comes a few seconds later", switch(
            store.rests(), lambda on: changing(lambda done: languages.free_memory(on, done))))
        if store.INSTALLED and not store.updates():
            row("refresh", "Updates", "New versions are on GitHub", button(tr("Open"), lambda: self.browse(f"{store.HOMEPAGE}/releases"), "btn"))
        elif store.INSTALLED:
            row("refresh", "Updates", tr("Wordkeep {version} is ready", version=self.ready) if self.ready else "New versions arrive with your system’s own updates",
                button(tr("Open"), self.get_update, "btn"))
        if not store.OURS:  # our package brings its own engine and updates it too
            check = button(tr("Check"), lambda: look(), "btn")

            def look():
                check.set_sensitive(False)
                store.run([store.VOXTYPE, "check-update"], lambda ok, out: (check.set_sensitive(True), self.say(
                    tr("You have the newest version") if "latest version" in out else tr("A newer version is out") if ok else tr("Could not check now"))))
            row("refresh", "Engine updates", "Voxtype turns your voice into text", check)
        row("bug", "Something is wrong", "Opens GitHub with your system and model filled in. You read it and send it yourself", button(tr("Report"), self.report, "btn"))
        row("bulb", "I have an idea", None, button(tr("Share"), lambda: self.browse(store.issue("idea.yml")), "btn"))
        row("code", "Source code", "Wordkeep is free and open source, under the MIT licence", button("GitHub", lambda: self.browse(store.HOMEPAGE), "btn"))
        if shown[0]:
            page.append(label(f"Wordkeep {store.VERSION}", "sub", "small", margin_top=22))

    def try_microphone(self, parent):
        if store.state() not in ("idle", "off", "stopped"):
            self.say(tr("Finish your dictation first"))
            return
        self.pop(parent, MicTest(self))

    def browse(self, address):
        def opened(launcher, result):
            try:
                launcher.launch_finish(result)
            except GLib.Error:
                self.say(tr("Could not open the browser"))
        Gtk.UriLauncher(uri=address).launch(self, None, opened)

    def report(self):
        """The facts take a moment to collect, so they are read off the interface thread."""
        found = {}

        def look():
            kind, m = models.current()
            found["system"] = ", ".join(filter(None, (store.system(), models.computer()["gpu"])))
            found["engine"] = f"Wordkeep {store.VERSION}, Voxtype {store.engine()}, " + ("another model" if kind == "other" else m.title)
            return True, ""
        models.background(look, lambda *_: self.browse(store.issue("bug.yml", **found)))

    def pick_look(self, b, name):
        store.set_pref("look", name)
        self.look(name)
        child = b.get_parent().get_first_child()
        while child:
            (child.add_css_class if child is b else child.remove_css_class)("here")
            child = child.get_next_sibling()

    def clear_all(self, parent):
        def yes():
            p.popdown()

            def work():
                store.forget_kept()
                return models._run([store.VOXTYPE, "history", "clear", "--yes"])[0], ""
            models.background(work, lambda ok, _why: (self.reload(), self.fill_settings(), self.say(tr("All deleted") if ok else tr("Could not delete them"))))
        p = self.pop(parent, box(label(tr("Delete every dictation? This can’t be undone."), wrap=True, max_width_chars=30),
                                 button(tr("Delete all"), yes, "btn", "bad"), vertical=True, gap=14, classes=("form",)))

    def change_keys(self, parent, what=store.TALK):
        hint = label(tr("Press the new keys"), "strong")
        note = label(tr("With Ctrl, Alt or Super, or an F key"), "sub", "small", wrap=True, max_width_chars=32)
        form = box(hint, note, vertical=True, gap=4, classes=("form",), focusable=True, width_request=280)
        p = self.pop(parent, form)
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)

        def pressed(_c, key, _code, mods):
            mods &= Gtk.accelerator_get_default_mod_mask()
            if key == Gdk.KEY_Escape and not mods:
                p.popdown()
                return True
            name = Gdk.keyval_name(Gdk.keyval_to_lower(key)) or ""
            if re.match(r"(Control|Shift|Alt|Super|Meta|Hyper|ISO)_", name):
                return True
            strong = mods & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK | Gdk.ModifierType.SUPER_MASK)
            if not strong and not re.fullmatch(r"F\d+|Pause|Scroll_Lock", name):
                note.set_text(tr("Add Ctrl, Alt or Super, or you could not type that key any more"))
                return True
            accel = Gtk.accelerator_name(Gdk.keyval_to_lower(key), mods).replace("<Primary>", "<Control>")
            used = store.shortcut_taken(accel, what)
            if used:
                note.set_text(tr("Your desktop already uses those for “{used}”", used=used))
                return True
            store.set_shortcut(accel, what)
            p.popdown()
            parent.set_child(self.keycaps(what))
            self.tile.mode = None
            self.tile.refresh()
            self.say(tr("Shortcut changed"))
            return True
        keys.connect("key-pressed", pressed)
        form.add_controller(keys)
        form.grab_focus()


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id="io.github.yigitcanozdemir.Wordkeep", flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.win = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        css = Gtk.CssProvider()
        css.load_from_path(str(Path(__file__).resolve().parent / "style.css"))
        # Above the user's own gtk.css, which recolours every libadwaita app.
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_USER + 50)

    def do_shutdown(self):
        learn.Recording.drop_all()
        Adw.Application.do_shutdown(self)

    def gone(self, win):
        if win is self.win:
            self.win = None

    def speak(self, code):
        """The app in another language: a new window in the same place."""
        store.set_pref("words", code)
        own_words.load()
        old = self.win
        self.win = Window(self, "settings")
        self.win.connect("destroy", self.gone)
        self.win.settings_tabs.choose("App")
        self.win.present()
        old.on_close()
        old.destroy()

    def do_command_line(self, line):
        page = next((a for a in line.get_arguments()[1:] if a in ("history", "names", "models", "settings")), None)
        if not self.win:
            self.win = Window(self, page or "history")
            self.win.connect("destroy", self.gone)
        elif page:
            self.win.go(page)
        self.win.present()
        return 0


if __name__ == "__main__":
    sys.exit(App().run(sys.argv))
