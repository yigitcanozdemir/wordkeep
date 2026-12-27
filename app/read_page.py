"""Reading names aloud: choose them, read three short sentences for each, see what was learned."""
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

import languages  # noqa: E402
import learn  # noqa: E402
import models  # noqa: E402
import store  # noqa: E402
from words import tr  # noqa: E402
from draw import Icon, Voice  # noqa: E402
from parts import Words, box, button, empty, info, label  # noqa: E402

AT_ONCE = 5  # names in one go: about a minute of reading


class ReadPage(Gtk.Box):
    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win, self.recording, self.timer, self.chosen = win, None, 0, []
        self.online = False  # this round goes to a service, also when the language is swapped meanwhile
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self.key)
        self.add_controller(keys)
        self.connect("unmap", lambda *_: self.stop())

    def open(self, names=()):
        """Starts with the given names, or with some that were never read."""
        self.chosen = list(names) or [n for n, heard in self.win.known.items() if not heard][:AT_ONCE]
        self.choose()

    # ---- which names

    def choose(self):
        self.stop()
        empty(self)
        self.append(box(label(tr("Read your names aloud"), "h1", wrap=True), info(
            tr("You read three short sentences for each name. Wordkeep learns how it sounds in your voice. Each recording is deleted as soon as it is read.")), gap=8))
        self.words = Words(self.chosen, self.win.field("", tr("Add a name, then Enter"), tr("Add a name")), self.begin)
        self.words.set_margin_top(26)
        self.append(self.words)
        self.append(box(button(tr("Start"), self.begin, "btn", "solid", icon="mic"), button(tr("Not now"), lambda: self.win.go("names"), "btn"), gap=10, margin_top=22))
        self.words.field.grab_focus()

    def begin(self):
        self.chosen = self.words.all()
        if not self.chosen:
            self.words.field.grab_focus()
            return
        if store.state() not in ("idle", "off", "stopped"):
            self.win.say(tr("Finish your dictation first"))
            return
        self.code, self.engine, self.online = store.language(), store.engine_words(), languages.online()[0]
        self.steps = [(name, s) for name in self.chosen for s in learn.sentences()]
        self.at, self.waiting, self.failed = 0, 0, ""
        self.forms, self.unclear = {name: [] for name in self.chosen}, []
        empty(self)
        self.count, self.line = label("", "strong"), label("", "words", wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, vexpand=True, valign=Gtk.Align.CENTER)
        self.voice = Voice()
        self.next_button = button(tr("Next"), self.next, "btn", "solid", tip=tr("Next sentence. Space works too"))
        self.append(box(self.count, self.line, self.voice, box(self.next_button, button(tr("Stop"), self.choose, "btn"), gap=10), vertical=True, gap=18,
                        classes=("tile", "live"), margin_top=8, height_request=330, valign=Gtk.Align.START))
        self.listen()

    # ---- reading

    def listen(self):
        name, sentence = self.steps[self.at]
        self.count.set_text(tr("{at} of {all}", at=self.at + 1, all=len(self.steps)))
        before, after = (GLib.markup_escape_text(p) for p in sentence.split("{}"))
        self.line.set_markup(f'{before}<u>{GLib.markup_escape_text(name)}</u>{after}')
        self.voice.clear()
        self.next_button.set_sensitive(True)
        self.next_button.grab_focus()
        try:
            self.recording = learn.Recording(self.engine)
        except OSError:
            self.win.say(tr("Could not open the microphone"))
            self.choose()
            return

        def tick():
            self.voice.add(min(1, self.recording.level() ** .5 * 1.25))
            return True
        self.timer = GLib.timeout_add(60, tick)

    def next(self):
        if not self.recording or not self.next_button.get_sensitive():
            return
        self.next_button.set_sensitive(False)
        GLib.timeout_add(250, self.finish, self.recording)  # the last word is often still being said

    def finish(self, recording):
        if recording is not self.recording:
            return False
        GLib.source_remove(self.timer)
        self.timer, self.recording = 0, None
        step, run = self.steps[self.at], self.steps
        self.waiting += 1
        learn.later(recording, lambda text, why: GLib.idle_add(self.got, run, step, text, why))
        self.at += 1
        if self.at < len(self.steps):
            self.listen()
        else:
            self.wait()
        return False

    def got(self, run, step, text, why):
        if run is not self.steps:
            return False  # from a round that was stopped
        self.waiting -= 1
        name, sentence = step
        form = learn.heard(sentence, text, name, self.code) if text is not None else None
        if form is None:
            self.unclear.append(step)
            self.failed = self.failed or why
        else:
            self.forms[name].append(form)
        if self.at >= len(self.steps) and not self.waiting:
            self.show_result()
        return False

    def wait(self):
        empty(self)
        self.append(box(Gtk.Spinner(spinning=True), label(tr("Listening to what you read"), "strong"), gap=12, margin_top=60, halign=Gtk.Align.CENTER))

    def key(self, _c, key, _code, _mods):
        if key == Gdk.KEY_Escape and self.recording:
            self.choose()
            return True
        return False

    def stop(self):
        """Leaving the page in the middle of a sentence: the microphone goes off and nothing is kept."""
        if self.timer:
            GLib.source_remove(self.timer)
        if self.recording:
            self.recording.drop()
        self.timer, self.recording, self.steps = 0, None, []
        self.offline()

    def offline(self):
        if self.online:
            self.online = False
            self.win.show_model()

    # ---- what was learned

    def show_result(self):
        empty(self)
        self.offline()
        self.append(label(tr("How your names came out"), "h1", wrap=True))
        judge, self.meaning = models.judges(self.code), {}
        rows = box(vertical=True, margin_top=20)
        for i, name in enumerate(self.chosen):
            unusual, common = learn.sort(self.forms[name], self.code)
            right = "" in self.forms[name]
            side = box(gap=6, valign=Gtk.Align.CENTER)
            for form in unusual + common:
                side.append(box(label(form, "strong"), classes=("heardtag", "still")))
            if right and not (unusual or common):
                side.append(box(Icon("check", 17), classes=("chosen",), tooltip_text=tr("Heard right every time")))
            if not self.forms[name]:
                side.append(label(tr("Not clear enough"), "sub"))
            row = box(box(label(name, "strong", hexpand=True, ellipsize=Pango.EllipsizeMode.END), side, gap=16), vertical=True, gap=8,
                      classes=("setrow", "first") if not i else ("setrow",))
            if common and judge:
                field = self.win.field(store.about(name)[0], tr("a database, a colleague"), tr("What {name} is", name=name))
                self.meaning[name] = field
                row.append(box(label(tr("What is {name}?", name=name), "sub", "small"), info(tr("“{heard}” can be an everyday word. With an answer, it changes only where the sentence fits. Without one, these words are not learned.", heard=common[0])), gap=4))
                row.append(field)
            elif common:
                row.append(label(tr("“{heard}” is everyday speech. Learning it needs a model that can judge it, such as Qwen3.5 4B, under Models, Tidying.", heard=common[0]), "sub", "small", wrap=True))
            row.get_first_child().set_margin_top(14)
            row.get_last_child().set_margin_bottom(14)
            rows.append(row)
        self.append(rows)
        if self.failed:
            self.append(label(self.failed, "sub", "small", wrap=True, margin_top=12))
        again = [n for n in self.chosen if any(step[0] == n for step in self.unclear)]
        ends = box(button(tr("Save"), self.save, "btn", "solid"), gap=10, margin_top=24)
        if again:
            ends.append(button(tr("Read the unclear ones again"), lambda: (self.save(stay=True), self.open(again)), "btn"))
        self.append(ends)

    def save(self, stay=False):
        added = sum(learn.keep(n, self.forms[n], self.meaning[n].get_text() if n in self.meaning else "", self.code) for n in self.chosen if self.forms[n])
        self.win.names_changed()
        self.win.say(tr("Learned {n} way you say them" if added == 1 else "Learned {n} ways you say them", n=added) if added else tr("Nothing new to learn"))
        if not stay:
            self.win.go("names")
