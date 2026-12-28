"""The first start: it sets up a new computer and never touches what is already there."""
import json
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

    def test_older_settings_notice_silence_too(self):
        store.CONFIG.parent.mkdir(parents=True, exist_ok=True)
        keeper = f"pre_recording_command = {json.dumps(start.models.KEEPER)}"
        ours = f'[output]\n{keeper}\n[vad]\nmodel = "{start.models.DETECTOR}"'
        for text, state, names in (('engine = "whisper"', "idle", ["vad.enabled", "vad.backend", "vad.model", "output.notification.on_no_speech", "output.pre_recording_command"]),
                                   ("[output.notification]\non_no_speech = true", "idle", ["vad.enabled", "vad.backend", "vad.model", "output.pre_recording_command"]),
                                   ('[output]\npre_recording_command = "python3 /old/keep.py & # wordkeep"\n[vad]\nmodel = "/old/silero-vad.bin"', "idle", ["vad.model", "output.pre_recording_command"]),
                                   (ours, "idle", None), ('[output]\npre_recording_command = "python3 /mine/keep.py &"\n[vad]\nenabled = false', "idle", None), ('engine = "whisper"', "off", None)):
            store.CONFIG.write_text(text)
            with mock.patch.object(start.models, "_applied", return_value=(True, "")) as applied, mock.patch.object(store, "state", return_value=state), \
                    mock.patch.object(start.models, "background", lambda work, done: done(*work())):
                start.models.catch_up(lambda *_: None)
            self.assertEqual([k for k, _v in applied.call_args[0][0]] if applied.called else None, names, text)

    def test_new_settings_are_valid_and_complete(self):
        start.write_settings("cohere", "a-model.gguf")
        c = store.config()
        self.assertEqual((c["engine"], c["cohere"]["model"]), ("cohere", "a-model.gguf"))
        self.assertEqual(c["output"]["post_process"]["command"], store.CLEANUP)
        self.assertEqual(store.names(), {})
        self.assertEqual(store.prefs()["cleanup"], {"kind": "rules"})
        self.assertTrue(c["vad"]["enabled"] and Path(c["vad"]["model"]).exists())
        self.assertTrue(start.models.keeps_recordings(c))
        self.assertEqual(c["output"]["notification"], {"on_transcription": False, "on_no_speech": False})  # no message for every dictation

    def test_cohere_stays_a_while_on_a_card(self):
        store.set_pref("free_memory", None)
        with mock.patch.object(start.models, "_pc", {"vram": 6141 * 2**20}):
            start.write_settings("cohere", "a-model.gguf")
            c = store.config()
            self.assertEqual((c["cohere"]["on_demand_loading"], c["inference"]["gpu_release"]), (False, "idle"))
            # settings from before that catch up, and those of somebody who chose the old way
            text = store.CONFIG.read_text().replace("on_demand_loading = false", "on_demand_loading = true").replace(start.models.OURS, "")
            store.CONFIG.write_text(text)
            for rested, changes in (({"cohere": None}, [("cohere.on_demand_loading", "false"), (start.models.RELEASE, "idle")]), ({}, None)):
                store.set_pref("rested", rested)
                with mock.patch.object(start.models, "_applied", return_value=(True, "")) as applied, mock.patch.object(store, "state", return_value="idle"), \
                        mock.patch.object(start.models, "background", lambda work, done: done(*work())):
                    start.models.catch_up(lambda *_: None)
                self.assertEqual(applied.call_args[0][0] if applied.called else None, changes)

    def test_memory_is_free_between_dictations_unless_they_said_no(self):
        for said, rests, noted in ((None, True, {"cohere": None}), (False, False, {})):
            store.CONFIG.unlink(missing_ok=True)
            store.set_pref("free_memory", said)
            with mock.patch.object(start.models, "_pc", {"vram": 0}):
                start.write_settings("cohere", "a-model.gguf")
            self.assertEqual((store.config()["cohere"]["on_demand_loading"], store.rests(), store.prefs()["rested"]), (rests, rests, noted))

    def test_an_online_choice_of_an_earlier_install_does_not_come_back(self):
        store.PREFS.parent.mkdir(parents=True, exist_ok=True)
        store.PREFS.write_text('{"cleanup": {"kind": "online", "service": "groq", "model": "x"}, "wanted": "old.gguf", "look": "black"}')
        start.write_settings("cohere", "a-model.gguf")
        now = store.prefs()
        self.assertEqual((now["cleanup"], now["wanted"], now["look"]), ({"kind": "rules"}, None, "black"))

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
