"""A dictation once more: hear it, and let another model write it."""
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk, Pango  # noqa: E402

import languages  # noqa: E402
import models  # noqa: E402
import store  # noqa: E402
from parts import box, button, empty, label  # noqa: E402
from words import tr  # noqa: E402


class Player:
    """Plays one sound at a time. failed() is called when it could not, not when somebody stopped it."""

    def __init__(self, failed, ended=lambda: None):
        self.failed, self.ended, self.now = failed, ended, None

    def play(self, path):
        self.stop()
        try:
            self.now = Gio.Subprocess.new(["paplay", str(path)], Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            self.failed()
            return

        def over(player, result):
            try:
                player.wait_check_finish(result)
                good = True
            except GLib.Error:
                good = False
            if player is self.now:
                self.now = None
                self.ended()
                if not good:
                    self.failed()
        self.now.wait_check_async(None, over)

    def stop(self):
        now, self.now = self.now, None
        if now:
            now.force_exit()
            self.ended()


class Again(Gtk.Box):
    """Lives in a popover beside the dictation."""

    def __init__(self, win, d):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12, width_request=320)
        self.add_css_class("form")
        self.win, self.d, self.round = win, d, 0
        self.player = Player(lambda: win.say(tr("Could not play it")), lambda: self.listening(False))
        self.connect("unmap", lambda *_: self.leave())
        self.top = box()
        self.append(self.top)
        self.listening(False)
        speak = [m for m in languages.speakers(d.language or store.language()) if m.installed]
        self.append(label(tr("Write it again with"), "sub", "small"))
        self.choices = box(vertical=True, gap=6)
        for m in speak:
            self.choices.append(button(m.title, lambda m=m: self.write(m), "btn"))
        if not speak:
            self.choices.append(label(tr("Get a model for this language on the Models page first"), wrap=True, max_width_chars=34))
        self.append(self.choices)
        self.answer = box(vertical=True, gap=10, visible=False)
        self.append(self.answer)

    def listening(self, on):
        empty(self.top)
        self.top.append(button(tr("Stop||a recording that plays") if on else tr("Listen"), self.player.stop if on else self.listen, "btn", "solid", icon="stop" if on else "play", hexpand=True))

    def listen(self):
        self.player.play(store.recording(self.d))
        if self.player.now:
            self.listening(True)

    def leave(self):
        self.round += 1  # an answer that comes later is not shown any more
        self.player.stop()

    def write(self, m):
        self.round += 1
        mine, found, code = self.round, [], self.d.language or store.language()
        tidied = languages.tidies(code) and languages.tidy_now() is not None  # another program of the person tidies its own way
        self.choices.set_sensitive(False)
        empty(self.answer)
        self.answer.append(label(tr("{model} is listening", model=m.title), "sub"))
        self.answer.set_visible(True)

        def show(ok, why):
            if mine != self.round:
                return
            self.choices.set_sensitive(True)
            empty(self.answer)
            text = found[0] if ok else ""
            if not text:
                self.answer.append(label(tr("It wrote nothing") if ok else why, wrap=True, max_width_chars=36))
                return
            words = label(text, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, max_width_chars=36, selectable=True)
            self.answer.append(Gtk.ScrolledWindow(child=words, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True, max_content_height=240))
            if text == self.d.text:
                self.answer.append(label(tr("The same as before"), "sub", "small"))
            else:
                self.answer.append(box(button(tr("Keep this one"), lambda: self.keep(text), "btn", "solid", hexpand=True),
                                       button("", lambda: self.win.copy(text), icon="copy", tip=tr("Copy")), gap=8))
        models.background(lambda: (found.append(models.write_again(self.d, m, tidied)), (True, ""))[1], show)

    def keep(self, text):
        win = self.win
        win.popover and win.popover.popdown()
        store.run([store.VOXTYPE, "history", "correct", self.d.id, "--", text],
                  lambda ok, _out: win.reload() if ok else win.say(tr("The dictation in History could not be corrected")))
