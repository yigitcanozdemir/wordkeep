"""Did you mean …? Only an offer, so it may be unsure, but it must not nag."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

if "scratch-home" not in os.environ.get("HOME", ""):
    _home = tempfile.TemporaryDirectory(prefix="scratch-home")
    os.environ["HOME"] = _home.name
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import guess  # noqa: E402
import store  # noqa: E402

NAMES = {"Claude Code": [], "Soniox": [], "Postgres": ["post rest"], "Blender": [], "Marcus": [], "GitHub": [], "Codex": [], "Glaido": []}


@unittest.skipUnless(os.path.exists("/usr/share/dict/words"), "needs a word list")
class Guess(unittest.TestCase):
    def test_what_sounds_like_a_name_is_offered(self):
        for text, offer in (("Ask cloud code to do it.", ("cloud code", "Claude Code")), ("I tried sonyox, and it works.", ("sonyox", "Soniox")),
                            ("Open the scene in blend her.", ("blend her", "Blender")), ("Back up post rest first.", ("post rest", "Postgres"))):
            with self.subTest(text):
                start, end, name = guess.guess(text, NAMES)
                self.assertEqual((text[start:end], name), offer)

    def test_ordinary_sentences_are_left_alone(self):
        for text in ("The cloud is grey and the code is long.", "He marks the page.", "The GPL and the MMC are fine.", "Please git push it now.",
                     "Ask Claude Code to do it.", "Look in blend/her for it.", "The clouds, code and all.", "Bence bu geliyor ama yarın", ""):
            with self.subTest(text):
                self.assertIsNone(guess.guess(text, NAMES))

    def test_each_question_once_and_never_after_a_no(self):
        said = [("3", "Ask cloud code."), ("2", "Cloud code did it."), ("1", "I like sonyox.")]
        self.assertEqual(guess.offers(said, NAMES, ()), {"3": (4, 14, "Claude Code"), "1": (7, 13, "Soniox")})
        self.assertEqual(guess.offers(said, NAMES, {("cloud code", "claude code")}), {"1": (7, 13, "Soniox")})

    def test_it_points_at_the_words_and_not_at_a_path_or_a_possessive(self):
        text = "Open /tmp/sonyox and then (sonyox's) page."
        start, end, name = guess.guess(text, NAMES)
        self.assertEqual(text[:start] + name + text[end:], "Open /tmp/sonyox and then (Soniox's) page.")


class Answers(unittest.TestCase):
    def setUp(self):
        store.TERMS.parent.mkdir(parents=True, exist_ok=True)
        store.TERMS.write_text("Claude Code\nPostgres: a database\nSoniox\n")
        store.PREFS.unlink(missing_ok=True)

    def test_a_no_is_remembered(self):
        store.refuse("Cloud Code", "Claude Code")
        store.refuse("cloud  code", "Claude Code")
        self.assertEqual(store.refused(), {("cloud code", "claude code")})

    @unittest.skipUnless(os.path.exists("/usr/share/dict/words"), "needs a word list")
    def test_a_yes_learns_everyday_words_only_with_a_meaning(self):
        self.assertTrue(store.accept("sonyox", "Soniox"))
        self.assertEqual(store.names()["Soniox"], ["sonyox"])
        self.assertFalse(store.accept("cloud code", "Claude Code"))
        self.assertEqual(store.names()["Claude Code"], [])
        self.assertTrue(store.accept("post rest", "Postgres"))
        self.assertEqual(store.about("Postgres")[1], {"post rest"})


if __name__ == "__main__":
    unittest.main()
