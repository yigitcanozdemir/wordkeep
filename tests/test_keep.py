"""The kept recordings: only of dictations that are in the history, for a week, and gone when somebody says so."""
import http.server
import datetime as dt
import json
import os
import struct
import threading
import socketserver
import sys
import tempfile
import time
import unittest
import wave
from pathlib import Path
from unittest import mock

_home = tempfile.TemporaryDirectory()
os.environ["HOME"] = _home.name
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import keep  # noqa: E402
import models  # noqa: E402
import sounds  # noqa: E402
import store  # noqa: E402


def now(work, done):
    done(*work())


class Kept(unittest.TestCase):
    def setUp(self):
        for folder in (keep.FOLDER, keep.HISTORY, keep.SETTINGS):
            folder.mkdir(parents=True, exist_ok=True)
            for f in folder.iterdir():
                f.unlink()

    def write(self, *entries):
        with open(keep.HISTORY / "2026-01-02.jsonl", "w") as f:
            for id, start, outcome in entries:
                at = dt.datetime.fromtimestamp(start).astimezone().isoformat(timespec="microseconds")
                f.write(json.dumps({"id": id, "ts_start": at.replace("+", "123+"), "outcome": outcome}) + "\n")

    def sound(self, name, size=1, days=0):
        f = keep.FOLDER / name
        with open(f, "wb") as out:
            out.truncate(size)
        os.utime(f, (time.time() - days * 86400,) * 2)
        return f

    def test_it_belongs_to_the_dictation_that_just_began(self):
        t = time.time()
        self.write(("before", t - 60, "delivered"), ("this", t - .1, "delivered"), ("next", t + 1, "delivered"))
        self.assertEqual(keep.entry(t)["id"], "this")
        self.assertIsNone(keep.entry(t - 30))
        self.assertIsNone(keep.entry(t, before={"this"}))  # a quick second one does not take the place of the first
        self.write(("a", t - .1, "delivered"), ("b", t - .4, "delivered"))
        self.assertIsNone(keep.entry(t))  # not clear, so nothing

    def test_only_what_the_history_has_stays(self):
        for outcome, yes in (("delivered", True), ("failed", True), ("cancelled", False), ("no_speech", False)):
            self.assertEqual(keep.stays({"id": "20260102-1", "outcome": outcome}), yes, outcome)
        self.assertFalse(keep.stays(None))
        self.assertFalse(keep.stays({"id": "../../x", "outcome": "delivered"}))

    def test_a_dictation_the_history_leaves_out_is_not_waited_for(self):
        with mock.patch.object(keep, "state", return_value="idle"):
            self.assertIsNone(keep.find(time.time(), patience=.1))

    def test_off_and_private_mean_no_sound(self):
        for prefs, history, yes in (({}, "enabled = true", True), ({"recordings": False}, "enabled = true", False), ({}, "enabled = false", False), ({}, "enabled = true\npaused = true", False)):
            (keep.SETTINGS / "app.json").write_text(json.dumps(prefs))
            (keep.SETTINGS / "config.toml").write_text(f"[history]\n{history}\n")
            self.assertEqual(keep.wanted(), yes, (prefs, history))

    def test_a_sleeping_clean_up_model_wakes_when_a_recording_starts(self):
        asked, asleep = [], [True]

        class Answer(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.do_POST()

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                asked.append(self.path)
                body = json.dumps({"is_sleeping": asleep[0]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def address_string(self):
                return "socket"

            def log_message(self, *_):
                pass
        prefs = keep.SETTINGS / "app.json"
        self.addCleanup(prefs.unlink, missing_ok=True)
        with tempfile.TemporaryDirectory() as run, mock.patch.dict(os.environ, XDG_RUNTIME_DIR=run):
            os.mkdir(f"{run}/wordkeep")
            keep.SETTINGS.mkdir(parents=True, exist_ok=True)
            with socketserver.ThreadingUnixStreamServer(f"{run}/wordkeep/tidy.sock", Answer) as server:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                for free, sleeps, tidies, paths in ((True, True, True, ["/props", "/v1/chat/completions"]), (True, False, True, ["/props"]), (False, True, True, []), (True, True, False, [])):
                    asked.clear()
                    (keep.SETTINGS / "config.toml").write_text('[output.post_process]\ncommand = "~/cleanup.py"\n' if tidies else "")
                    asleep[0] = sleeps
                    prefs.write_text(json.dumps({"free_memory": free, "cleanup": {"kind": "own", "model": "x"}}))
                    keep.wake()
                    self.assertEqual(asked, paths)
                server.shutdown()
            prefs.write_text(json.dumps({"free_memory": True, "cleanup": {"kind": "own", "model": "x"}}))
            os.unlink(f"{run}/wordkeep/tidy.sock")
            keep.wake()  # nothing there: no trouble for the dictation

    def test_what_has_left_the_history_goes(self):
        self.write(("here", time.time(), "delivered"))
        here, gone = self.sound("here.flac"), self.sound("gone.flac")
        with mock.patch.object(keep, "known", return_value=None):  # not readable just now
            keep.tidy_up()
        self.assertTrue(gone.exists())
        keep.tidy_up()
        self.assertEqual((here.exists(), gone.exists()), (True, False))

    def test_it_stops_before_the_next_dictation(self):
        seen = iter(["idle", "recording", "recording", "transcribing", "recording", "recording"])
        with mock.patch.object(keep, "state", lambda: next(seen)), mock.patch.object(keep.time, "sleep"):
            keep.talk(time.time(), lambda: True)
        self.assertEqual(next(seen), "recording")  # the second one was never listened to

    def test_what_goes_anyway_takes_no_room(self):
        self.write(("a", time.time(), "delivered"), ("b", time.time(), "delivered"))
        a, b = self.sound("a.flac", 200 * 10**6, days=3), self.sound("b.flac", 200 * 10**6, days=2)
        orphan = self.sound("c.flac", 300 * 10**6)
        keep.tidy_up()
        self.assertEqual([f.exists() for f in (a, b, orphan)], [True, True, False])

    def test_tidying_does_not_hide_that_a_recording_failed(self):
        keep.TROUBLE.touch()
        with mock.patch.object(sys, "argv", ["keep.py", "--tidy"]):
            keep.main()
        self.assertTrue(keep.TROUBLE.exists())

    def test_never_another_microphone(self):
        for device, yes in (("default", True), ("sysdefault:CARD=Yeti", False)):
            (keep.SETTINGS / "config.toml").write_text(f'[history]\nenabled = true\n[audio]\ndevice = "{device}"\n')
            self.assertEqual(keep.same_microphone(), yes)
        with mock.patch.object(keep.subprocess, "Popen") as recorder, mock.patch.object(sys, "argv", ["keep.py"]):
            keep.main()
        self.assertFalse(recorder.called)
        self.assertTrue(keep.TROUBLE.exists())  # Settings says so

    def test_old_ones_go_and_then_the_oldest_until_it_fits(self):
        self.write(*((n, time.time(), "delivered") for n in ("old", "a", "b", "c")))
        self.sound("old.flac", days=8)
        self.sound(".1.part", days=1)
        a, b, c = (self.sound(f"{n}.flac", 200 * 10**6, days=d) for n, d in (("a", 3), ("b", 2), ("c", 1)))
        keep.tidy_up()
        self.assertEqual(sorted(keep.FOLDER.iterdir()), [b, c])
        self.assertFalse(a.exists())

    def test_deleting_a_dictation_deletes_its_sound(self):
        d = store.Dictation({"id": "x1", "ts_start": "2026-01-02T10:00:00+00:00"})
        for ok in (False, True):
            f = self.sound("x1.flac")
            with mock.patch.object(store, "run", lambda _args, done, ok=ok: done(ok, "")):
                store.forget(d, lambda *_: None)
            self.assertEqual(f.exists(), not ok)
        with mock.patch.object(store, "run", lambda _args, done: done(True, "")), mock.patch.object(Path, "unlink", side_effect=PermissionError):
            said = []
            store.forget(d, said.append)
        self.assertEqual(said, [False])
        self.sound("x2.flac")
        self.sound(".1.part")
        store.forget_kept()
        self.assertEqual(list(keep.FOLDER.iterdir()), [])

    def test_the_switch(self):
        answers = []
        with mock.patch.object(models, "background", now), mock.patch.object(models, "_applied", return_value=(True, "")) as applied:
            store.CONFIG.write_text('[output]\npre_recording_command = "hyprctl dispatch submap x"')
            models.keep_recordings(True, lambda ok, why: answers.append(ok))
            self.assertFalse(applied.called)  # the person's own command stays
            store.CONFIG.write_text('engine = "whisper"')
            models.keep_recordings(True, lambda ok, why: answers.append(ok))
            self.assertEqual(applied.call_args[0][0], [("output.pre_recording_command", models.KEEPER)])
            f = self.sound("x.flac")
            models.keep_recordings(False, lambda ok, why: answers.append(ok))
        self.assertEqual(answers, [False, True, True])
        self.assertFalse(f.exists() or keep.wanted())

    def test_written_again_without_leaving_the_computer(self):
        self.sound("x1.flac")
        d = store.Dictation({"id": "x1", "ts_start": "2026-01-02T10:00:00+00:00", "language": "tr"})
        for kind, tidied, calls in (("rules", True, 1), ("online", True, 0), ("rules", False, 0)):
            store.set_pref("cleanup", {"kind": kind, "service": "groq", "model": "x"})
            with mock.patch.object(sounds, "to_wav"), mock.patch.object(models, "transcribe", return_value="şey evet"), \
                    mock.patch.object(models, "_run", return_value=(True, "evet", "")) as run:
                self.assertEqual(models.write_again(d, models.LOCAL[3], tidied), "evet" if calls else "şey evet")
            self.assertEqual(run.call_count, calls, kind)
            self.assertTrue(not calls or "--here" in run.call_args[0][0])

    def test_the_clean_up_itself_refuses_to_go_online(self):
        """The choice can change between our look at it and the start of the clean-up."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("cleanup_here", Path(__file__).resolve().parents[1] / "cleanup/cleanup.py")
        c = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(c)
        (keep.SETTINGS / "app.json").write_text('{"cleanup": {"kind": "online", "service": "groq", "model": "x"}}')
        with mock.patch.object(c, "HERE", str(keep.SETTINGS)):
            for words, kind in ((["cleanup.py"], "online"), (["cleanup.py", "--here"], "rules")):
                with mock.patch.object(sys, "argv", words):
                    self.assertEqual(c.choice()["kind"], kind)

    def test_a_sound_becomes_a_plain_wav(self):
        a, b = keep.FOLDER / "a.wav", keep.FOLDER / "b.wav"
        said = struct.pack("<4000h", *range(4000))
        with wave.open(str(a), "wb") as w:
            w.setparams((1, 2, 16000, 0, "NONE", ""))
            w.writeframes(said)
        try:
            sounds.to_wav(a, b)
        except OSError as e:
            self.skipTest(str(e))
        with wave.open(str(b)) as w:
            self.assertEqual((w.getframerate(), w.readframes(9999)), (16000, said))


if __name__ == "__main__":
    unittest.main()
