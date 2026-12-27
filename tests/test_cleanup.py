"""The promise of the clean-up: it never puts words in your mouth. No model is needed here."""
import sys
import time
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cleanup"))
import cleanup as c  # noqa: E402

NAMES = {"claudecode", "codex", "hetzner", "docker"}


class Judging(unittest.TestCase):
    def test_a_model_that_was_not_safe_at_it_is_not_asked(self):
        maybe = [("win", "Nguyen", "a colleague")]
        with mock.patch.object(c, "chat", return_value="NAME") as chat, mock.patch.object(c, "CHOICE", {"kind": "own", "judges": ["tr"]}):
            self.assertEqual(c.where_it_fits("We can still win", maybe, time.monotonic() + 3), "We can still win")
        chat.assert_not_called()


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

    def test_words_are_not_joined(self):
        self.assertEqual(c.merge("I am now here", "I am nowhere", NAMES), "I am now here")
        self.assertEqual(c.merge("a follow up on fast api", "A follow-up on FastAPI.", {"fastapi"}), "A follow-up on FastAPI.")

    @unittest.skipUnless(c.ORDINARY, "needs /usr/share/dict/words")
    def test_two_everyday_words_are_not_guessed_into_a_name(self):
        self.assertEqual(c.merge("we have some slack time", "We have some Stack Lime", {"stacklime"}), "We have some slack time")
        self.assertEqual(c.merge("ask claud coad", "Ask Claude Code", NAMES), "Ask Claude Code")

    def test_a_service_cannot_send_the_key_elsewhere(self):
        self.assertIsNone(c.Stay().redirect_request(None, None, 302, "", {}, "https://elsewhere.example"))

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



@unittest.skipUnless(c.KNOWN, "needs /usr/share/dict/words")
class Sound(unittest.TestCase):
    NAMES = ["Hetzner", "Visual Studio", "Kubernetes", "JSON", "Docker", "Vercel", "Harbor"]

    def test_an_unknown_word_that_sounds_like_a_name_becomes_it(self):
        for heard, right in (("the hats nur server is down", "the Hetzner server is down"), ("Open visual studeo.", "Open Visual Studio."),
                             ("deploy to versel, then wait", "deploy to Vercel, then wait"), ("Hetzna's disk is full", "Hetzner's disk is full")):
            self.assertEqual(c.near_misses(heard, self.NAMES), right)

    def test_known_words_stay(self):
        for said in ("Jason is late again", "the visual style of the studio", "a Dockerfile for the docker", "see hetzna.example/visual_studeo", "the vers-al flag", "a harbour in the centre"):
            self.assertEqual(c.near_misses(said, self.NAMES), said)


class Sense(unittest.TestCase):
    """The model only answers questions here, so a stand-in shows what each answer leads to."""
    MAYBE = [("post grass", "Postgres", "a database")]

    def setUp(self):
        self.chat, self.choice = c.chat, c.CHOICE
        c.CHOICE = {"kind": "ollama"}

    def tearDown(self):
        c.chat, c.CHOICE = self.chat, self.choice

    def fits(self, *answers, said="Restart post grass. Then wait.", maybe=None):
        left = list(answers)

        def chat(*_):
            a = left.pop(0)
            if isinstance(a, Exception):
                raise a
            return a
        c.chat = chat
        return c.where_it_fits(said, maybe or self.MAYBE, c.time.monotonic() + 3)

    def test_three_times_yes_writes_the_name(self):
        self.assertEqual(self.fits("NAME", "2", "1"), "Restart Postgres. Then wait.")

    def test_any_doubt_keeps_the_words(self):
        for answers in (("WORDS",), ("NAME", "1"), ("NAME", "2", "2"), ("maybe?",), (OSError("no model"),)):
            self.assertEqual(self.fits(*answers), "Restart post grass. Then wait.")

    def test_without_a_model_or_a_meaning_the_words_stay(self):
        self.assertEqual(self.fits(maybe=[("post grass", "Postgres", "")]), "Restart post grass. Then wait.")
        c.CHOICE = {"kind": "rules"}
        self.assertEqual(self.fits(), "Restart post grass. Then wait.")

    def test_the_tidying_cannot_overrule_it(self):
        said = "mow the post grass today"
        self.assertEqual(c.merge(said, "Mow the Postgres today", {"postgres"}, {"postgrass"}), "Mow the post grass today")


if __name__ == "__main__":
    unittest.main()
