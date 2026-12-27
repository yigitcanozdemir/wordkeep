"""Every language of the app is complete, and never touches what a person said."""
import ast
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1] / "app"
_home = tempfile.TemporaryDirectory()
os.environ["HOME"] = _home.name
sys.path.insert(0, str(APP))
import languages  # noqa: E402
import models  # noqa: E402
import store  # noqa: E402
import tidy  # noqa: E402
import words  # noqa: E402

PARTS = re.compile(r"\{\w+\}")


def texts():
    """Everything the code hands to tr() and count(), and the lists it reads from."""
    out = {",", "word", "words", "dictation", "dictations", "name", "names"}
    for file in APP.glob("*.py"):
        tree = ast.parse(file.read_text(encoding="utf-8"))
        for n in ast.walk(tree):
            called = getattr(n.func, "id", getattr(n.func, "attr", "")) if isinstance(n, ast.Call) else ""
            if called == "tr" and n.args:
                pieces = {id(p) for f in ast.walk(n.args[0]) if isinstance(f, (ast.JoinedStr, ast.BinOp)) for p in ast.walk(f)}  # put together at run time
                out |= {c.value for c in ast.walk(n.args[0]) if isinstance(c, ast.Constant) and isinstance(c.value, str) and id(c) not in pieces}
            if called == "row" and file.name == "wordkeep.py":  # it translates its title and explanation itself
                out |= {c.value for a in n.args[1:3] for c in ast.walk(a) if isinstance(c, ast.Constant) and isinstance(c.value, str) and " " in c.value + " " and c.value[:1].isupper()}
    for m in (*models.LOCAL, *models.ONLINE, *tidy.MODELS):
        out.add(m.about)
    out |= {"Your own server", "{model}, on your graphics card", "{model}, on your processor", "Writing||a tab of the settings"}
    out |= {english for english, _own in languages.NAMES.values()}
    return out


class Complete(unittest.TestCase):
    def test_nothing_is_missing_and_every_part_is_there(self):
        # Names of models and companies are the same everywhere.
        same = {"", "Voxtral", "Nova", "Scribe", "GPT Transcribe", "Whisper"}
        for code in words.LANGUAGES:
            if code == "en":
                continue
            said = json.loads((words.FOLDER / f"{code}.json").read_text(encoding="utf-8"))
            missing = sorted(t for t in texts() - same if t not in said)
            self.assertEqual(missing, [], f"{code}.json lacks these")
            for text, own in said.items():
                self.assertEqual(sorted(PARTS.findall(text)), sorted(PARTS.findall(own)), text)
                self.assertTrue(own.strip(), text)

    def test_no_text_of_ours_skips_the_translation(self):
        """A text that has a translation but is written into the interface without tr()."""
        said = set(json.loads((words.FOLDER / "tr.json").read_text(encoding="utf-8")))
        for file in ("wordkeep", "models_page", "read_page", "welcome_page", "languages_page"):
            tree = ast.parse((APP / f"{file}.py").read_text(encoding="utf-8"))
            for n in ast.walk(tree):
                if isinstance(n, ast.Call) and getattr(n.func, "id", "") in ("label", "button", "info"):
                    bare = [a.value for a in n.args[:1] if isinstance(a, ast.Constant)] + [k.value.value for k in n.keywords if k.arg == "tip" and isinstance(k.value, ast.Constant)]
                    self.assertEqual([b for b in bare if b in said], [], f"{file}.py:{n.lineno}")


class Turkish(unittest.TestCase):
    def setUp(self):
        store.PREFS.parent.mkdir(parents=True, exist_ok=True)
        store.set_pref("words", "tr")
        words.load()

        def back():
            store.set_pref("words", "en")
            words.load()
        self.addCleanup(back)

    def test_numbers_and_order(self):
        self.assertEqual(words.count(1234, "word"), "1.234 kelime")
        self.assertEqual(words.tr("{words} today", words=words.count(74, "word")), "Bugün 74 kelime")
        self.assertEqual(sorted(["Yunanca", "Çince", "Danca", "Çekçe", "İngilizce", "Hintçe", "Arapça"], key=words.order),
                         ["Arapça", "Çekçe", "Çince", "Danca", "Hintçe", "İngilizce", "Yunanca"])

    def test_the_choice_wins_over_the_computer(self):
        with mock.patch.object(words, "_computer", "tr"):
            self.assertEqual(words.language(), "tr")
            store.set_pref("words", None)
            self.assertEqual(words.language(), "tr")
            store.set_pref("words", "en")
            self.assertEqual(words.language(), "en")
        with mock.patch.object(words, "_computer", "en"):
            store.set_pref("words", None)
            words.load()
            self.assertEqual(words.tr("Settings"), "Settings")


if __name__ == "__main__":
    unittest.main()
