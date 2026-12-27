"""Names and dictations on disk, in a throwaway home folder."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

_home = tempfile.TemporaryDirectory()
os.environ["HOME"] = _home.name
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import store as s  # noqa: E402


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
    def test_reads_days_and_skips_broken_lines(self):
        s.HISTORY.mkdir(parents=True, exist_ok=True)
        d = {"id": "1", "ts_start": "2026-01-02T10:00:00.123456789+00:00", "raw_text": "I use cloud code",
             "text": "I use Claude Code", "audio_ms": 2000, "outcome": "delivered"}
        (s.HISTORY / "2026-01-02.jsonl").write_text(json.dumps(d) + "\n{broken\n")
        found = s.dictations()
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].names_fixed(), [(2, 3, "cloud")])


class Microphone(unittest.TestCase):
    def test_set_with_and_without_a_line_and_refuse_bad_names(self):
        s.run = lambda *_a: None
        self.assertIsNone(s.microphone())
        s.UNIT.parent.mkdir(parents=True, exist_ok=True)
        s.UNIT.write_text("[Service]\nExecStart=voxtype daemon\n")
        for name in ("mic.one", "mic.two"):
            s.set_microphone(name)
            self.assertEqual(s.microphone(), name)
        s.set_microphone("x\nExecStart=/bin/bad")
        self.assertNotIn("bad", s.UNIT.read_text())


class Feedback(unittest.TestCase):
    def test_a_report_fills_the_form_and_keeps_the_person_out(self):
        address = s.issue("bug.yml", system="Ubuntu 26.04 & more", engine="")
        self.assertTrue(address.startswith("https://github.com/"))
        self.assertIn("template=bug.yml&system=Ubuntu+26.04+%26+more", address)
        self.assertNotIn("engine=", address)
        for private in (os.path.expanduser("~"), os.uname().nodename):
            self.assertNotIn(private, s.system())


if __name__ == "__main__":
    unittest.main()
