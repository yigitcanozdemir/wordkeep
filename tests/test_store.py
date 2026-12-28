"""Names and dictations on disk, in a throwaway home folder."""
import gzip
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_home = tempfile.TemporaryDirectory()
os.environ["HOME"] = _home.name
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import store as s  # noqa: E402


class Updates(unittest.TestCase):
    def said(self, installed, candidate):
        return f"wordkeep:\n  Installed: {installed}\n  Candidate: {candidate}\n  Version table:\n *** {installed} 100\n        100 /var/lib/dpkg/status"

    def test_only_a_version_the_system_offers_is_an_update(self):
        self.assertEqual(s.newer(self.said("0.1.0~beta.1", "0.1.0")), "0.1.0")
        self.assertEqual(s.newer(self.said("0.1.0", "0.2.0~beta.1")), "0.2.0-beta.1")
        for nothing in (self.said("0.1.0", "0.1.0"), self.said("(none)", "0.1.0"), self.said("0.1.0", "(none)"), "", "N: Unable to locate package"):
            with self.subTest(nothing):
                self.assertIsNone(s.newer(nothing))

    def test_run_from_the_source_there_is_nothing_to_update(self):
        seen = []
        with mock.patch.object(s, "run") as run:
            s.update(seen.append)
            with mock.patch.object(s, "INSTALLED", True), mock.patch.object(s, "SOURCE", Path(_home.name) / "wordkeep.sources"):
                self.assertFalse(s.updates())
                s.SOURCE.write_text("Types: deb\n")
                self.assertTrue(s.updates())
                s.SOURCE.write_text("Types: deb\nEnabled: no\n")
                self.assertFalse(s.updates())
        run.assert_not_called()
        self.assertEqual(seen, [None])


class Names(unittest.TestCase):
    def setUp(self):
        s.TERMS.parent.mkdir(parents=True, exist_ok=True)
        s.TERMS.write_text("# my names\nClaude Code = cloud code\nHetzner\n")

    def test_teach_keeps_the_known_spelling(self):
        s.teach("claude code", "Clothed, coat.")
        self.assertEqual(s.names()["Claude Code"], ["cloud code", "clothed coat"])

    def test_rename_and_remove_leave_the_rest(self):
        s.save_name("Hetzner Cloud", ["hats nur"], old="Hetzner")
        s.remove_name("Claude Code")
        self.assertEqual(s.TERMS.read_text(), "# my names\nHetzner Cloud = hats nur\n")

    def test_a_name_cannot_break_the_file(self):
        s.save_name("A = b, c", [])
        self.assertIn("A b c", s.names())


class History(unittest.TestCase):
    def setUp(self):
        s.HISTORY.mkdir(parents=True, exist_ok=True)
        for f in s.HISTORY.iterdir():
            f.unlink()

    def test_reads_days_and_skips_broken_lines(self):
        s.HISTORY.mkdir(parents=True, exist_ok=True)
        d = {"id": "1", "ts_start": "2026-01-02T10:00:00.123456789+00:00", "raw_text": "I use cloud code",
             "text": "I use Claude Code", "audio_ms": 2000, "outcome": "delivered"}
        (s.HISTORY / "2026-01-02.jsonl").write_text(json.dumps(d) + "\n{broken\n")
        found = s.dictations()
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].fixed, [(2, 3, "cloud")])

    def test_keys_pressed_by_accident_leave_no_row(self):
        line = lambda i, ms, outcome: json.dumps({"id": i, "ts_start": f"2026-01-02T10:00:0{i}+00:00", "audio_ms": ms, "outcome": outcome}) + "\n"  # noqa: E731
        (s.HISTORY / "2026-01-02.jsonl").write_text(line("1", 400, "no_speech") + line("2", 9000, "no_speech") + line("3", 400, "failed"))
        self.assertEqual([d.id for d in s.dictations()], ["3", "2"])  # speech that was missed, and what failed, must be seen

    def test_days_the_engine_packed_stay_visible(self):
        s.HISTORY.mkdir(parents=True, exist_ok=True)
        line = lambda i, text: json.dumps({"id": i, "ts_start": f"2026-01-0{i}T10:00:00+00:00", "text": text, "outcome": "delivered"}) + "\n"  # noqa: E731
        with gzip.open(s.HISTORY / "2026-01-03.jsonl.gz", "wt") as f:
            f.write(line("3", "packed"))
        (s.HISTORY / "2026-01-04.jsonl").write_text(line("4", "new"))
        (s.HISTORY / "2026-01-05.jsonl.gz").write_bytes(b"damaged")
        (s.HISTORY / "2026-01-06.jsonl.gz").write_bytes(gzip.compress(b"x")[:10] + b"\xff" * 30)
        self.assertEqual([d.text for d in s.dictations()], ["new", "packed"])
        self.assertEqual([d.text for d in s.dictations(packed=False)], ["new"])
        (s.HISTORY / "2026-01-03.jsonl").write_text(line("3", "packed"))  # both are there for a moment
        self.assertEqual(len(s.dictations()), 2)
        same = s.dictations()[0]
        self.assertIs(s.dictations()[0], same)  # read once
        with open(s.HISTORY / "2026-01-04.jsonl", "a") as f:
            f.write(line("6", "newer"))
        self.assertEqual([d.text for d in s.dictations()], ["newer", "new", "packed"])
        (s.HISTORY / "2026-01-04.jsonl").unlink()
        s.dictations()
        self.assertNotIn(s.HISTORY / "2026-01-04.jsonl", s._days)

    def test_a_correction_leaves_longer_words_alone(self):
        self.assertEqual(s.corrected("post the postbox to post", "post", "Postgres"), "Postgres the postbox to Postgres")

    def test_delete_all_takes_what_the_engine_keeps_elsewhere(self):
        state = Path(os.environ["HOME"]) / "state"
        kept = [state / "voxtype/failed-audio/a.wav", state / "voxtype/undelivered/b.txt"]
        for f in kept:
            f.parent.mkdir(parents=True)
            f.touch()
        with mock.patch.dict(os.environ, XDG_STATE_HOME=str(state)):
            s.forget_kept()
        self.assertFalse(any(f.exists() for f in kept))


class Microphone(unittest.TestCase):
    def test_set_with_and_without_a_line_and_refuse_bad_names(self):
        self.assertIsNone(s.microphone())
        s.UNIT.parent.mkdir(parents=True, exist_ok=True)
        s.UNIT.write_text("[Service]\nExecStart=voxtype daemon\n")
        for name in ("mic.one", "mic.two"):
            self.assertTrue(s.set_microphone(name))
            self.assertEqual(s.microphone(), name)
        self.assertFalse(s.set_microphone("x\nExecStart=/bin/bad"))
        self.assertNotIn("bad", s.UNIT.read_text())
        self.assertTrue(s.set_microphone(None))
        self.assertEqual(s.UNIT.read_text(), "[Service]\nExecStart=voxtype daemon\n")



class Meaning(unittest.TestCase):
    def setUp(self):
        s.TERMS.parent.mkdir(parents=True, exist_ok=True)
        s.TERMS.write_text("# mine\nPostgres: a database = post gress, post grass?\nHetzner = hats nur\n")

    def test_the_file_reads_as_plain_names(self):
        self.assertEqual(s.names(), {"Postgres": ["post gress", "post grass"], "Hetzner": ["hats nur"]})
        self.assertEqual(s.about("postgres"), ("a database", {"post grass"}))
        self.assertEqual(s.about("Hetzner"), ("", set()))

    def test_editing_keeps_what_was_said_about_it(self):
        s.save_name("Postgres", ["post grass", "pose grass"])
        self.assertIn("Postgres: a database = post grass?, pose grass\n", s.TERMS.read_text())
        s.save_name("PostgreSQL", ["post grass"], old="Postgres")
        self.assertIn("PostgreSQL: a database = post grass?\n", s.TERMS.read_text())
        s.remove_name("PostgreSQL")
        self.assertEqual(s.TERMS.read_text(), "# mine\nHetzner = hats nur\n")

    def test_new_files_are_private_and_old_ones_keep_their_permissions(self):
        f = s.TERMS.with_name("fresh")
        s.write(f, "a")
        self.assertEqual(f.stat().st_mode & 0o777, 0o600)
        f.chmod(0o640)
        s.write(f, "b")
        self.assertEqual((f.stat().st_mode & 0o777, f.read_text(), len(list(f.parent.glob(".fresh*")))), (0o640, "b", 0))

    @unittest.skipUnless(s.everyday("grass"), "needs /usr/share/dict/words")
    def test_everyday_words_are_careful_only_with_a_meaning(self):
        s.teach("Claude Code", "cloud code", "a coding assistant")
        s.teach("Nginx", "engine")
        s.teach("Hetzner", "hetsna", "a hosting company")
        text = s.TERMS.read_text()
        self.assertIn("Claude Code: a coding assistant = cloud code?\n", text)
        self.assertIn("Nginx = engine\n", text)
        self.assertIn("Hetzner: a hosting company = hats nur, hetsna\n", text)


class Feedback(unittest.TestCase):
    def test_a_report_fills_the_form_and_keeps_the_person_out(self):
        address = s.issue("bug.yml", system="Ubuntu 26.04 & more", engine="")
        self.assertTrue(address.startswith("https://github.com/"))
        self.assertIn("template=bug.yml&system=Ubuntu+26.04+%26+more", address)
        self.assertNotIn("engine=", address)
        for private in (os.path.expanduser("~"), os.uname().nodename):
            self.assertNotIn(private, s.system())


class Bar(unittest.TestCase):
    def test_another_desktop_has_no_bar_and_nothing_breaks(self):
        with mock.patch.object(s.Gio.SettingsSchemaSource, "get_default", return_value=None):
            said = []
            s.bar_waits(said.append)
            self.assertEqual((s.overlay_on(), s.set_overlay(True), said), (False, False, [False]))

    def test_a_logout_is_asked_for_only_when_gnome_does_not_know_the_bar(self):
        for on, answer, waits in ((True, ({},), True), (True, ({"state": 1.0},), False), (True, None, False), (False, ({},), False)):
            said = []
            with mock.patch.object(s, "overlay_on", return_value=on), mock.patch.object(s, "_call", lambda *a: a[-1](answer, None)):
                s.bar_waits(said.append)
            self.assertEqual(said, [waits])


if __name__ == "__main__":
    unittest.main()
