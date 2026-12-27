"""Two languages: each with a model that speaks it, its own misheard words, and a clean-up that knows which one it is."""
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
_home = tempfile.TemporaryDirectory()
os.environ["HOME"] = _home.name
sys.path.insert(0, str(ROOT / "app"))
import languages  # noqa: E402
import learn  # noqa: E402
import models  # noqa: E402
import start  # noqa: E402
import store  # noqa: E402

BIG, SMALL = {"vram": 24 * 2**30, "cores": 16, "ram": 64 * 10**9}, {"vram": 0, "cores": 4, "ram": 8 * 10**9}
COHERE, QWEN = models.LOCAL[0], next(m for m in models.LOCAL if m.engine == "gguf")


def cleanup(code):
    """The clean-up as it runs for one language."""
    spec = importlib.util.spec_from_file_location(f"cleanup_{code}", ROOT / "cleanup/cleanup.py")
    c = importlib.util.module_from_spec(spec)
    with mock.patch.object(sys, "argv", ["cleanup.py", "--language", code]):
        spec.loader.exec_module(c)
    return c


class Base(unittest.TestCase):
    def setUp(self):
        folder = store.TERMS.parent
        folder.mkdir(parents=True, exist_ok=True)
        for f in folder.iterdir():
            f.unlink()
        store.TERMS.write_text("# mine\nDocker: containers = dokker\nPostgres\n")
        point = mock.patch.object(store, "_point_shortcut")
        point.start()
        self.addCleanup(point.stop)


class Models(Base):
    def test_every_language_has_a_model_on_every_computer(self):
        for code in languages.NAMES:
            for pc in (BIG, SMALL):
                self.assertIn(code, languages.best(code, pc).speaks)

    def test_turkish_never_offers_cohere(self):
        self.assertNotIn(COHERE, languages.speakers("tr"))
        self.assertIs(languages.best("tr", BIG), QWEN)
        self.assertEqual(languages.best("tr", {**BIG, "vram": 3 * 2**30}).title, "Qwen3-ASR Small")
        self.assertEqual(languages.best("tr", SMALL).title, "Whisper Small")
        self.assertIs(languages.best("en", BIG), COHERE)

    def test_a_model_that_does_not_speak_it_is_refused(self):
        said = []
        with mock.patch.object(models, "_apply") as apply:
            languages.choose("en", "tr", {"en": COHERE, "tr": COHERE}, lambda ok, why: said.append((ok, why)))
        apply.assert_not_called()
        self.assertEqual(said, [(False, "Cohere 2.0 does not speak Turkish")])

    def test_the_second_language_is_a_profile(self):
        c = dict(languages.profile_changes("tr", QWEN))
        self.assertEqual(c["profiles.wordkeep-tr.engine"], "gguf")
        self.assertEqual(c["profiles.wordkeep-tr.language"], "tr")
        self.assertTrue(c["profiles.wordkeep-tr.post_process_command"].endswith("--language tr"))


class Swapping(Base):
    def test_the_keys_follow_the_language(self):
        self.assertEqual(store.talk("toggle"), ["record", "toggle"])
        self.assertFalse(store.swap())
        store.set_languages(["en", "tr"], "en")
        with mock.patch.object(store, "state", return_value="idle"):
            self.assertTrue(store.swap())
            self.assertEqual(store.talk("toggle"), ["record", "toggle", "--profile", "wordkeep-tr"])
            self.assertTrue(store.swap())
        self.assertEqual(store.language(), "en")

    def test_not_in_the_middle_of_a_dictation(self):
        store.set_languages(["en", "tr"], "en")
        with mock.patch.object(store, "state", return_value="recording"):
            self.assertFalse(store.swap())
        self.assertEqual(store.language(), "en")


class Heard(Base):
    def test_each_language_keeps_its_own(self):
        store.set_languages(["en", "tr"], "tr")
        self.assertEqual(store.names(), {"Docker": [], "Postgres": []})
        store.save_name("Docker", ["doktor", "dokır"], fit={"doktor"})
        self.assertEqual(store.TERMS.read_text(), "# mine\nDocker: containers = dokker\nPostgres\n")
        self.assertEqual((store.TERMS.parent / "terms.tr.txt").read_text(), "Docker = doktor?, dokır\n")
        store.set_languages(["en", "tr"], "en")
        self.assertEqual(store.names()["Docker"], ["dokker"])

    def test_a_new_name_is_in_both_and_a_rename_and_removal_too(self):
        store.set_languages(["en", "tr"], "tr")
        store.save_name("Figma", ["fikma"])
        store.set_languages(["en", "tr"], "en")
        self.assertEqual(store.names()["Figma"], [])
        store.save_name("Figma Pro", [], old="Figma")
        self.assertEqual((store.TERMS.parent / "terms.tr.txt").read_text(), "Figma Pro = fikma\n")
        store.remove_name("Figma Pro")
        self.assertNotIn("Figma", store.TERMS.read_text() + (store.TERMS.parent / "terms.tr.txt").read_text())

    def test_reading_aloud_is_careful_without_a_word_list(self):
        store.set_languages(["en", "tr"], "tr")
        self.assertEqual(learn.heard("Dün {} hakkında konuştuk.", "Dün doktor hakkında konuştuk.", "Docker"), "doktor")
        self.assertEqual(learn.keep("Postgres", ["posgires"]), 0)
        self.assertEqual(learn.keep("Postgres", ["posgires"], "a database"), 1)
        self.assertIn("posgires?", (store.TERMS.parent / "terms.tr.txt").read_text())

    def test_a_language_without_sentences(self):
        self.assertEqual(learn.heard("{}", "Hats nur.", "Hetzner"), "hats nur")
        self.assertEqual(learn.heard("{}", "Hetzner", "Hetzner"), "")
        self.assertIsNone(learn.heard("{}", "", "Hetzner"))


class Turkish(Base):
    def setUp(self):
        super().setUp()
        self.c = cleanup("tr")
        self.c.HERE = str(store.TERMS.parent)

    def test_a_doctor_is_no_docker(self):
        said = "Doktor günde en az iki litre su içmemi önerdi."
        self.assertEqual(self.c.near_misses(said, ["Docker"]), said)
        self.assertEqual(self.c.merge(said, said.replace("Doktor", "Docker"), {"docker"}), said)

    def test_words_said_twice_are_meant(self):
        said = "Yavaş yavaş gel, tek tek anlat."
        self.assertEqual(self.c.merge(said, "Yavaş gel, tek anlat.", set()).lower(), said.lower())

    def test_dotted_and_dotless_i(self):
        self.assertEqual(self.c.merge("ışık açık", "Işık açık.", set()), "Işık açık.")
        self.assertEqual(self.c.merge("ılık su", "ilik su", set()), "ılık su")
        self.assertEqual(self.c.drop_fillers("için"), "İçin")

    def test_only_what_was_learned_in_turkish(self):
        (store.TERMS.parent / "terms.tr.txt").write_text("Docker = doktor?, dokır\n")
        terms, fixes, maybe = self.c.load_terms()
        self.assertEqual((terms, fixes, maybe), (["Docker", "Postgres"], [("dokır", "Docker")], [("doktor", "Docker", "containers")]))

    def test_german_um_stays(self):
        self.assertEqual(cleanup("de").drop_fillers("Es geht um das Haus"), "Es geht um das Haus")


class FirstStart(Base):
    def test_the_settings_are_in_the_chosen_language(self):
        store.CONFIG.unlink(missing_ok=True)
        start.write_settings(QWEN.engine, QWEN.name, "tr")
        c = store.config()
        self.assertEqual((c["gguf"]["language"], c["text"]["language"], store.pair()), ("tr", "tr", ["tr"]))
        self.assertTrue(c["output"]["post_process"]["command"].endswith("--language tr"))
        store.CONFIG.unlink()
        start.write_settings("parakeet", "parakeet-ultra-Q8_0.gguf", "de")
        self.assertNotIn("language", store.config()["parakeet"])


if __name__ == "__main__":
    unittest.main()
