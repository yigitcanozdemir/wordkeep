"""The promise of the clean-up: it never puts words in your mouth. No model is needed here."""
import os
import sys
import tempfile
import time
import subprocess
import unittest
from unittest import mock
from pathlib import Path

_home = tempfile.TemporaryDirectory()
os.environ["HOME"] = _home.name  # never the names and choices of the person who runs this

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cleanup"))
import cleanup as c  # noqa: E402

NAMES = {"claudecode", "codex", "hetzner", "docker"}


class Judging(unittest.TestCase):
    def test_a_model_that_was_not_safe_at_it_is_not_asked(self):
        maybe = [("win", "Nguyen", "a colleague")]
        with mock.patch.object(c, "chat", return_value="NAME") as chat, mock.patch.object(c, "CHOICE", {"kind": "own", "judges": ["tr"]}):
            self.assertEqual(c.where_it_fits("We can still win", maybe, time.monotonic() + 3), "We can still win")
        chat.assert_not_called()


class WhatIsSent(unittest.TestCase):
    def test_without_a_choice_nobody_is_asked(self):
        self.assertEqual(c.CHOICE, {"kind": "rules"})
        with mock.patch.object(c, "chat") as chat:
            c.ask("So um yes", ["Maya"])
        chat.assert_not_called()

    def test_a_service_gets_only_the_names_that_may_be_in_the_sentence(self):
        with mock.patch.object(c, "CHOICE", {"kind": "online", "service": "groq", "model": "x"}), mock.patch.object(c, "chat", return_value="") as chat:
            c.ask("Move it to hetzna now", ["Hetzner", "Maya", "Claude Code"])
        prompt = chat.call_args.args[0][0]["content"]
        self.assertIn("Hetzner", prompt)
        self.assertNotIn("Maya", prompt)
        self.assertNotIn("Claude", prompt)

    def test_only_known_services_have_an_address(self):
        with mock.patch.object(c, "CHOICE", {"kind": "online", "service": "../groq", "url": "https://elsewhere.example", "model": "x"}), \
                mock.patch.object(c, "open", mock.mock_open(read_data="key"), create=True), self.assertRaises(KeyError):
            c.chat([], 1, 1)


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

    @unittest.skipUnless(c.KNOWN, "needs /usr/share/dict/words")
    def test_the_short_way_through_the_dictionary_gives_the_same_words(self):
        with open("/usr/share/dict/words", encoding="utf-8") as f:
            lines = [w.rstrip("\n") for w in f]
        self.assertEqual(c.KNOWN, {c.norm(w) for w in lines if w})
        self.assertEqual(c.ORDINARY, {w.strip() for w in lines if w[:1].islower()})

    @unittest.skipUnless(c.ORDINARY, "needs /usr/share/dict/words")
    def test_two_everyday_words_are_not_guessed_into_a_name(self):
        self.assertEqual(c.merge("we have some slack time", "We have some Stack Lime", {"stacklime"}), "We have some slack time")
        self.assertEqual(c.merge("ask claud coad", "Ask Claude Code", NAMES), "Ask Claude Code")

    def test_a_service_cannot_send_the_key_elsewhere(self):
        self.assertIsNone(c.Stay().redirect_request(None, None, 302, "", {}, "https://elsewhere.example"))

    def test_numbers_and_signs_stay(self):
        for said, tidy in (("The dose is 1.5 mg", "The dose is 15 mg"), ("We will pay -50", "We will pay 50"), ("We will pay - 50", "We will pay 50"), ("about 50 % of it", "about 50 of it"),
                           ("about 50% of it", "about 50 of it"), ("write it in C++ today", "write it in C today"), ("at 10:30 or 1,000", "at 1030 or 1.000")):
            self.assertEqual(c.merge(said, tidy, NAMES), said)
        self.assertEqual(c.merge("so at 10:30 we pay 1.5", "So, at 10:30, we pay 1.5.", NAMES), "So, at 10:30, we pay 1.5.")
        self.assertEqual(c.merge("ask gpt4 now", "Ask GPT-4 now", {"gpt4"}), "Ask GPT-4 now")

    @unittest.skipUnless(c.ORDINARY, "needs /usr/share/dict/words")
    def test_an_apostrophe_can_make_another_word(self):
        self.assertEqual(c.merge("they were late", "They we're late", NAMES), "They were late")
        self.assertEqual(c.merge("i dont know", "I don't know.", NAMES), "I don't know.")

    def test_signs_nobody_can_see_are_left_out(self):
        self.assertEqual(c.merge("send it to claude code", "Send it\u202e to Claude\u200b Code", NAMES), "Send it to Claude Code")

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



class NoNamesYet(unittest.TestCase):
    def test_it_tidies_without_a_file_of_names(self):
        """Beside a Voxtype of the person's own nobody has made that file."""
        with tempfile.TemporaryDirectory() as home:
            r = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / "cleanup/cleanup.py")], input="So um I asked them to fix the the tests",
                               capture_output=True, text=True, env={**os.environ, "HOME": home}, timeout=30)
        self.assertEqual(r.stdout.strip(), "So I asked them to fix the tests")

if __name__ == "__main__":
    unittest.main()
