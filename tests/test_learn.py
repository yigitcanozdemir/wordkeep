"""Learning from names read aloud, with a stand-in for the microphone and the speech model."""
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_home = tempfile.TemporaryDirectory()
os.environ["HOME"] = _home.name
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import learn  # noqa: E402
import store  # noqa: E402

ABOUT, LIKE, MORE = learn.SENTENCES["en"]


class Heard(unittest.TestCase):
    def test_it_finds_what_was_written_for_the_name(self):
        for sentence, text, want in ((ABOUT, "I talked about Post Chris yesterday.", "post chris"), (LIKE, "We really like Codco here.", "codco"),
                                     (MORE, "Tell me more about wind, please.", "wind"), (ABOUT, "And I talked about Hai Yen yesterday", "hai yen"),
                                     (LIKE, "We really like Claude Code here.", "")):
            self.assertEqual(learn.heard(sentence, text, "Claude Code"), want)

    def test_an_unclear_sentence_teaches_nothing(self):
        for text in ("", "Thank you.", "We really like it", "We really like all of the things that are over here"):
            self.assertIsNone(learn.heard(LIKE, text, "Nguyen"))


@unittest.skipIf(store.everyday("nwin"), "needs /usr/share/dict/words")
class Keep(unittest.TestCase):
    def setUp(self):
        store.TERMS.parent.mkdir(parents=True, exist_ok=True)
        store.TERMS.write_text("Nguyen = nugen\nClaude Code\n")

    def test_everyday_words_need_a_meaning(self):
        self.assertEqual(learn.keep("Nguyen", ["wind", "nwin", "wind", ""]), 1)
        self.assertEqual(store.TERMS.read_text(), "Nguyen = nugen, nwin\nClaude Code\n")
        self.assertEqual(learn.keep("Nguyen", ["wind", "nwin"], "a colleague"), 1)
        self.assertEqual(store.TERMS.read_text(), "Nguyen: a colleague = nugen, nwin, wind?\nClaude Code\n")

    def test_a_name_heard_right_changes_nothing(self):
        before = store.TERMS.read_text()
        self.assertEqual(learn.keep("Claude Code", ["", ""]), 0)
        self.assertEqual(store.TERMS.read_text(), before)

    def test_a_new_name_is_added_even_when_heard_right(self):
        learn.keep("Maya", [""])
        self.assertIn("Maya", store.names())


class NoWordList(unittest.TestCase):
    def test_every_word_may_be_an_everyday_one(self):
        with mock.patch.object(store, "_english", set()):
            self.assertTrue(store.everyday("nwin"))


class RecordingIsDeleted(unittest.TestCase):
    def tool(self, name, body):
        p = Path(_home.name) / "bin" / name
        p.parent.mkdir(exist_ok=True)
        p.write_text("#!/bin/sh\n" + body)
        p.chmod(p.stat().st_mode | stat.S_IXUSR)
        return str(p)

    def setUp(self):
        self.path, self.voxtype = os.environ["PATH"], store.VOXTYPE
        self.tool("parecord", 'for f; do :; done; head -c 4044 /dev/zero | tr "\\0" "\\100" > "$f"; exec sleep 5\n')
        os.environ["PATH"] = f"{_home.name}/bin:{self.path}"

    def tearDown(self):
        os.environ["PATH"], store.VOXTYPE = self.path, self.voxtype

    def test_trying_the_microphone_keeps_it_until_dropped(self):
        r = learn.Recording()
        r.stop()
        self.assertTrue(r.path.exists())
        r.drop()
        self.assertFalse(r.path.exists())

    def test_when_the_app_closes(self):
        r = learn.Recording()
        learn.Recording.drop_all()
        r.proc.wait(5)
        self.assertFalse(r.path.exists())
        self.assertFalse(learn.Recording.pending)

    def test_after_success_and_after_failure(self):
        for body, want in (('echo "Processing 9 samples"; echo; echo "We really like Codco here."\n', "We really like Codco here."), ("echo broken >&2; exit 1\n", None)):
            store.VOXTYPE = self.tool("voxtype", body)
            r = learn.Recording()
            self.assertEqual(stat.S_IMODE(r.path.stat().st_mode), 0o600)
            for _ in range(100):
                if r.path.stat().st_size >= 4044:
                    break
                learn.threading.Event().wait(.02)
            self.assertGreater(r.level(), .4)
            if want:
                self.assertEqual(r.text(), want)
            else:
                with self.assertRaisesRegex(RuntimeError, "broken"):
                    r.text()
            self.assertFalse(r.path.exists())


if __name__ == "__main__":
    unittest.main()
