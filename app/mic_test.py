"""Trying the microphone: say something, hear it back, and read what the speech model made of it."""
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

import learn  # noqa: E402
import models  # noqa: E402
import store  # noqa: E402
from words import tr  # noqa: E402
from draw import Icon, Voice  # noqa: E402
from parts import box, button, empty, label  # noqa: E402

LONGEST = 8  # seconds


def judge(peak):
    """What the loudest moment says about the microphone, or None when it is fine."""
    if peak < .01:
        return tr("Nothing came in. Is the microphone muted, or is it another one?")
    if peak < .08:
        return tr("Very quiet. Move closer, or turn it up in the sound settings")
    if peak > .985:
        return tr("Too loud. Turn it down a little in the sound settings")
    return None


class MicTest(Gtk.Box):
    """Lives in a popover. The recording is gone as soon as that closes."""

    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12, width_request=320)
        self.add_css_class("form")
        self.win, self.recording, self.timer, self.player = win, None, 0, None
        self.connect("unmap", lambda *_: self.stop())
        self.listen()

    def listen(self):
        self.stop()
        empty(self)
        self.peak, self.left = 0.0, LONGEST * 1000
        self.voice = Voice()
        self.append(label(tr("Say a sentence"), "strong"))
        self.append(self.voice)
        self.append(button(tr("Done"), self.finish, "btn", "solid"))
        try:
            self.recording = learn.Recording(store.engine_words())
        except OSError:
            self.tell(tr("Could not open the microphone"))
            return
        self.timer = GLib.timeout_add(60, self.tick)

    def tick(self):
        now = self.recording.level()
        self.peak, self.left = max(self.peak, now), self.left - 60
        self.voice.add(min(1, now ** .5 * 1.25))
        if self.left > 0:
            return True
        self.timer = 0
        self.finish()
        return False

    def finish(self):
        self.quiet()
        r = self.recording
        if not r:
            return
        empty(self)
        wrong = judge(self.peak)
        self.append(box(Icon("check" if not wrong else "mic", 20), label(wrong or tr("Your microphone works"), "strong", wrap=True, max_width_chars=30), gap=10))
        self.heard = label(tr("Reading what you said"), "sub", wrap=True, max_width_chars=34)
        self.append(self.heard)
        listen = button(tr("Listen"), self.play, "btn", "solid", hexpand=True)
        listen.set_sensitive(False)
        self.append(box(listen, button(tr("Again"), self.listen, "btn", icon="mic"), gap=8))
        silent, found = self.peak < .01, []

        def stopped(ok, why):
            if r is not self.recording:
                return
            listen.set_sensitive(ok)
            if not ok or silent:
                self.heard.set_text(why)
                return
            models.background(lambda: (found.append(models.transcribe(r.path, r.engine)), (True, ""))[1], show)

        def show(ok, why):
            if r is self.recording:
                self.heard.set_text(tr("It wrote: “{said}”", said=found[0]) if ok and found[0] else tr("It wrote nothing") if ok else why)
        models.background(lambda: (r.stop(), (True, ""))[1], stopped)

    def play(self):
        self.silence()

        def ended(player, result):
            try:
                player.wait_check_finish(result)
            except GLib.Error:
                if player is self.player:  # nobody stopped it
                    self.win.say(tr("Could not play it"))
        try:
            self.player = Gio.Subprocess.new(["paplay", str(self.recording.path)], Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            self.win.say(tr("Could not play it"))
            return
        self.player.wait_check_async(None, ended)

    def tell(self, text):
        empty(self)
        self.append(label(text, "strong", wrap=True, max_width_chars=30))

    def silence(self):
        player, self.player = self.player, None
        if player:
            player.force_exit()

    def quiet(self):
        if self.timer:
            GLib.source_remove(self.timer)
        self.timer = 0

    def stop(self):
        self.quiet()
        self.silence()
        if self.recording:
            self.recording.drop()
        self.recording = None
