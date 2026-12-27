"""The first start: it sets up a new computer and never touches what is already there."""
import os
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

_home = tempfile.TemporaryDirectory()
os.environ["HOME"] = _home.name
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import start  # noqa: E402
import store  # noqa: E402


class FirstStart(unittest.TestCase):
    def setUp(self):
        for f in (store.CONFIG, store.TERMS, store.PREFS):
            f.unlink(missing_ok=True)
        point = mock.patch.object(store, "_point_shortcut", return_value=True)  # the desktop's own settings, which a server lacks
        point.start()
        self.addCleanup(point.stop)
        self.detector = mock.patch.object(start.models, "get_detector", return_value=False).start()
        self.addCleanup(mock.patch.stopall)

    def test_silence_is_noticed_from_the_first_start(self):
        for there in (True, False):
            self.detector.return_value = there
            start.write_settings("cohere", "a-model.gguf")
            with mock.patch.object(start.models, "start_engine", return_value=(True, "")), mock.patch.object(start.models, "background", lambda work, done: done(*work())):
                start.switch_on(lambda *_: None)
            self.assertEqual(store.config().get("vad"), {"enabled": True, "backend": "whisper", "threshold": .5} if there else None)
            store.CONFIG.unlink()

    def test_older_settings_get_it_once_and_a_choice_stays(self):
        self.detector.return_value = True
        store.CONFIG.parent.mkdir(parents=True, exist_ok=True)
        for text, times in (('engine = "whisper"', 1), ("[vad]\nenabled = false", 0)):
            store.CONFIG.write_text(text)
            with mock.patch.object(start.models, "_applied", return_value=(True, "")) as applied, mock.patch.object(start.models, "background", lambda work, done: done(*work())):
                start.models.notice_silence(lambda *_: None)
            self.assertEqual(applied.call_count, times)

    def test_new_settings_are_valid_and_complete(self):
        start.write_settings("cohere", "a-model.gguf")
        c = store.config()
        self.assertEqual((c["engine"], c["cohere"]["model"]), ("cohere", "a-model.gguf"))
        self.assertEqual(c["output"]["post_process"]["command"], store.CLEANUP)
        self.assertEqual(store.names(), {})
        self.assertEqual(store.prefs()["cleanup"], {"kind": "rules"})

    def test_nothing_that_exists_is_overwritten(self):
        store.CONFIG.parent.mkdir(parents=True, exist_ok=True)
        store.CONFIG.write_text('engine = "whisper"')
        store.TERMS.write_text("Maya = my a\n")
        store.PREFS.write_text('{"cleanup": {"kind": "ollama", "model": "x"}, "look": "black"}')
        start.write_settings("cohere", "a-model.gguf")
        self.assertEqual(tomllib.loads(store.CONFIG.read_text()), {"engine": "whisper"})
        self.assertEqual(store.names(), {"Maya": ["my a"]})
        self.assertEqual(store.prefs(), {"cleanup": {"kind": "ollama", "model": "x"}, "look": "black"})


    def test_when_the_engine_does_not_start_the_next_start_asks_again(self):
        for ok in (True, False):
            start.write_settings("cohere", "a-model.gguf")
            with mock.patch.object(start.models, "start_engine", return_value=(ok, "")), mock.patch.object(start.models, "background", lambda work, done: done(*work())):
                start.switch_on(lambda *_: None)
            self.assertEqual(store.CONFIG.exists(), ok)
            store.CONFIG.unlink(missing_ok=True)

    def test_settings_somebody_changed_meanwhile_stay(self):
        start.write_settings("cohere", "a-model.gguf", "tr")

        def fails():
            store.CONFIG.write_text('engine = "whisper"')
            return False, ""
        with mock.patch.object(start.models, "start_engine", fails), mock.patch.object(start.models, "background", lambda work, done: done(*work())):
            start.switch_on(lambda *_: None)
        self.assertEqual(store.config(), {"engine": "whisper"})

    def test_another_try_in_english_forgets_the_language_before(self):
        start.write_settings("gguf", "x", "tr")
        store.CONFIG.unlink()
        start.write_settings("cohere", "a-model.gguf", "en")
        self.assertEqual(store.pair(), ["en"])


class WhichEngine(unittest.TestCase):
    def test_a_voxtype_that_was_there_first_stays_in_charge(self):
        with tempfile.TemporaryDirectory() as d:
            package, units = Path(d) / "wordkeep", Path(d) / "units"
            units.mkdir()
            self.assertFalse(store.packaged(package, [units]))
            (package / "engine").mkdir(parents=True)
            (package / "engine/voxtype").touch()
            self.assertTrue(store.packaged(package, [units]))
            (units / "voxtype.service").touch()
            self.assertFalse(store.packaged(package, [units]))


if __name__ == "__main__":
    unittest.main()
