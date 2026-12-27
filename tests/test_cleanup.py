"""The promise of the clean-up: it never puts words in your mouth. No model is needed here."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cleanup"))
import cleanup as c  # noqa: E402

NAMES = {"claudecode", "codex", "hetzner", "docker"}


class KeepsYourWords(unittest.TestCase):
    def test_an_empty_names_list_does_not_stop_the_clean_up(self):
        said = "So um I asked them to fix the tests"
        self.assertEqual(c.near_misses(said, []), said)
        self.assertEqual(c.near_misses(said, ["Claude Code"]), said)

    def test_a_reworded_answer_is_refused(self):
        said = "I want to go to the shop because I need some milk"
        self.assertEqual(c.merge(said, "I need to visit the store for milk", NAMES), said)

    def test_added_words_are_left_out(self):
        self.assertEqual(c.merge("send it today", "Please send it today, thanks", NAMES), "send it today,")

    def test_fillers_go(self):
        self.assertEqual(c.merge("so um I agree", "So I agree.", NAMES), "So I agree.")

    def test_meant_repeats_stay(self):
        self.assertEqual(c.merge("very very good", "very good", NAMES), "very very good")

    def test_a_misheard_name_is_accepted(self):
        self.assertEqual(c.merge("move it to hetzna now", "move it to Hetzner now", NAMES), "move it to Hetzner now")

    @unittest.skipUnless(c.ORDINARY, "needs /usr/share/dict/words")
    def test_an_everyday_word_is_not_guessed_into_a_name(self):
        self.assertEqual(c.merge("the locker is full", "the Docker is full", NAMES), "the locker is full")


class Fixes(unittest.TestCase):
    def test_taught_name_across_a_pause(self):
        self.assertEqual(c.apply_fixes("try Cloud, Code again", [("cloud code", "Claude Code")]), "try Claude Code again")

    def test_not_inside_another_word(self):
        self.assertEqual(c.apply_fixes("codecsets", [("codecs", "Codex")]), "codecsets")

    def test_stutter(self):
        self.assertEqual(c.unstutter("the, the, the problem"), "the problem")
        self.assertEqual(c.unstutter("very very good"), "very very good")

    def test_rules_only(self):
        said = "So, um, I agree. Uh the umbrella is hers"
        self.assertEqual(c.merge(said, c.drop_fillers(said), NAMES), "So, I agree. the umbrella is hers")

    @unittest.skipUnless(c.ORDINARY, "needs /usr/share/dict/words")
    def test_everyday_words_never_become_names(self):
        self.assertEqual(c.near_misses("the rest is a locker", ["Rust", "Docker"]), "the rest is a locker")

    def test_chunks_lose_nothing(self):
        text = "One two three. " * 200
        self.assertEqual(" ".join(c.chunks(text)).split(), text.split())


if __name__ == "__main__":
    unittest.main()
