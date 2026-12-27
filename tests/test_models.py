"""Choosing models, without an engine, a key or the network."""
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

if "scratch-home" not in os.environ.get("HOME", ""):
    _home = tempfile.TemporaryDirectory(prefix="scratch-home")
    os.environ["HOME"] = _home.name
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import models as m  # noqa: E402

GB = 2**30


class Suggestion(unittest.TestCase):
    def pick(self, vram, cores, ram):
        return m.suggested({"gpu": None, "vram": vram * GB, "cores": cores, "ram": ram * GB})

    def test_by_computer(self):
        self.assertEqual(self.pick(24, 16, 64), "cohere-transcribe-2.0-Q8_0.gguf")
        self.assertEqual(self.pick(4, 8, 16), "cohere-transcribe-2.0-nano-Q8_0.gguf")
        self.assertEqual(self.pick(0, 4, 8), "small.en")
        self.assertEqual(self.pick(0, 2, 4), "base.en")

    def test_every_suggestion_can_be_downloaded(self):
        names = {x.name for x in m.LOCAL}
        for pc in ((24, 16, 64), (0, 8, 16), (0, 4, 8), (0, 2, 4)):
            self.assertIn(self.pick(*pc), names)


class CardName(unittest.TestCase):
    def test_long_names_keep_whole_words(self):
        for gpu, lines in (("RTX 3090 Ti", ("RTX", "3090", "Ti")), ("RTX 4070 Ti SUPER", ("RTX", "4070", "Ti SUPER")), ("RTX 4090 Laptop GPU", ("RTX", "4090", "Laptop")),
                           ("RTX PRO 6000 Blackwell Workstation Edition", ("RTX PRO", "6000", "Blackwell")), ("RTX 2000 Ada Generation", ("RTX", "2000", "Ada")),
                           ("Tesla V100-SXM2-32GB", ("Tesla", "V100", "")), ("Quadro RTX 5000 with Max-Q Design", ("Quadro", "5000", "Max-Q")),
                           ("GTX 1660 SUPER", ("GTX", "1660", "SUPER")), ("TITAN RTX", ("", "TITAN", "RTX")), ("AMD graphics", ("", "AMD", "graphics"))):
            self.assertEqual(m.card_name(gpu), lines)


class InUse(unittest.TestCase):
    def test_local_online_and_unknown(self):
        self.assertEqual(m.current({"engine": "whisper", "whisper": {"model": "small.en"}})[1].title, "Whisper Small English")
        self.assertEqual(m.current({"engine": "whisper", "whisper": {"model": "small.en", "mode": "remote", "remote_provider": "groq"}})[1].id, "groq")
        self.assertEqual(m.current({"engine": "whisper", "whisper": {"mode": "remote", "remote_endpoint": "http://localhost"}})[1].id, "custom")
        self.assertEqual(m.current({"engine": "deepgram"})[1].id, "deepgram")
        self.assertEqual(m.current({"engine": "gguf", "gguf": {"model": "new.gguf"}}), ("other", "new.gguf"))


class Promises(unittest.TestCase):
    def test_no_service_rewords_or_skips_the_clean_up(self):
        by = {o.id: dict(m.online_changes(o)) for o in m.ONLINE}
        self.assertEqual(by["assemblyai"]["assemblyai.cleanup"], "false")
        for id in ("deepgram", "soniox"):
            self.assertEqual(by[id][f"{id}.streaming"], "false")
        self.assertEqual(by["elevenlabs"]["elevenlabs.mode"], "batch")

    def test_the_key_of_one_service_never_reaches_another(self):
        for o in m.ONLINE:
            named = dict(m.online_changes(o, keyed=True)).get("whisper.remote_api_key_file")
            self.assertEqual(named, str(m.KEYS / "custom") if o.id == "custom" else None, o.id)

    def test_the_app_and_the_clean_up_know_the_same_addresses(self):
        text = (Path(__file__).resolve().parents[1] / "cleanup/cleanup.py").read_text()
        for o in m.ONLINE:
            self.assertEqual(bool(o.api), f'"{o.id}": "{o.api}"' in text, o.id)

    def test_models_that_run_elsewhere_are_not_on_this_computer(self):
        found = {"models": [{"name": "qwen3.5:4b", "size": 1}, {"name": "big:120b-cloud", "size": 1}, {"name": "mine", "remote_host": "https://ollama.com", "size": 1}]}
        opener = mock.Mock()
        opener.open.return_value = mock.MagicMock(__enter__=lambda _s: io.BytesIO(json.dumps(found).encode()))
        with mock.patch.object(m.urllib.request, "build_opener", return_value=opener):
            self.assertEqual(m.ollama_models(), [("qwen3.5:4b", 1)])

    def test_a_key_is_never_sent_without_encryption_across_the_internet(self):
        own = next(o for o in m.ONLINE if o.id == "custom")
        said = []
        m.use_online(own, "secret", "", "http://example.com/v1", lambda ok, why: said.append(ok))
        self.assertEqual(said, [False])
        for good in ("https://example.com/v1", "http://localhost:8080", "http://192.168.1.9:8000/v1", "http://[::1]:80"):
            self.assertTrue(m.safe_address(good), good)
        for bad in ("http://10.evil.com", "http://192.168.1.9.evil.com", "http://8.8.8.8", "ftp://localhost", "localhost", "", "https://me:secret@example.com/v1", "https://example.com/v1?key=secret"):
            self.assertFalse(m.safe_address(bad), bad)


class Leftovers(unittest.TestCase):
    def test_a_stopped_download_can_be_seen_and_deleted(self):
        w = next(x for x in m.LOCAL if x.name == "small")
        self.assertEqual((w.part.name, m.begun(w)), (".ggml-small.bin.part", 0))
        w.part.parent.mkdir(parents=True, exist_ok=True)
        w.part.write_bytes(b"12345")
        self.assertEqual(m.begun(w), 5)
        self.assertTrue(m.remove(w))
        self.assertFalse(w.part.exists())

    def test_ollama_frees_the_memory_of_a_model_that_is_not_used_any_more(self):
        old = {"kind": "ollama", "model": "qwen3.5:4b"}
        for now, asked in (({"kind": "own", "model": "x"}, 1), ({"kind": "ollama", "model": "other"}, 1), (old, 0)):
            with mock.patch.object(m, "tidy", return_value=now), mock.patch.object(m.urllib.request, "build_opener") as opener:
                m.let_go(old)
            self.assertEqual(opener.return_value.open.call_count, asked)


class Settings(unittest.TestCase):
    """A stand-in for Voxtype keeps the settings, and refuses what the test wants it to."""
    def setUp(self):
        m.store.CONFIG.parent.mkdir(parents=True, exist_ok=True)
        m.store.CONFIG.write_text('[whisper]\nremote_api_key_file = "old"\nmode = "remote"\n')
        self.addCleanup(m.store.CONFIG.unlink)
        self.addCleanup(m.store.PREFS.unlink, missing_ok=True)

    def test_what_could_not_be_removed_changes_nothing(self):
        before = m.store.CONFIG.read_text()
        with mock.patch.object(m, "_run", return_value=(False, "", "no")), mock.patch.object(m, "_restart") as restart:
            self.assertFalse(m._apply([("whisper.remote_api_key_file", None)], True)[0])
            restart.assert_not_called()
        self.assertEqual(m.store.CONFIG.read_text(), before)

    def test_what_was_never_there_is_fine(self):
        with mock.patch.object(m, "_run", return_value=(False, "", "no")), mock.patch.object(m, "_restart", return_value=True):
            self.assertTrue(m._apply([("profiles.wordkeep-tr", None)], False)[0])
            self.assertFalse(m._apply([("whisper", None), ("whisper.mode", "local")], False)[0])  # still there, so old parts would stay
        self.assertTrue(m._set(m.store.CONFIG, "whisper.mode"))
        self.assertFalse(m._set(m.store.CONFIG, "whisper.mode.more"))

    def test_another_server_does_not_get_the_key(self):
        own = next(o for o in m.ONLINE if o.id == "custom")
        m.KEYS.mkdir(exist_ok=True)
        (m.KEYS / "custom").write_text("secret")
        self.addCleanup((m.KEYS / "custom").unlink, missing_ok=True)
        m.store.set_pref("server", "https://mine.example/v1")

        def file(key, address):
            with mock.patch.object(m, "_apply", return_value=(False, "")) as apply, mock.patch.object(m, "_run", return_value=(True, "", "")), \
                    mock.patch.object(m, "background", lambda work, done: done(*work())):
                m.use_online(own, key, "", address, lambda *_: None)
            return dict(apply.call_args.args[0])["whisper.remote_api_key_file"]
        self.assertIsNone(file("", "https://other.example/v1"))
        self.assertIsNone(file("", "https://mine.example:8443/v1"))
        self.assertIsNotNone(file("", "https://mine.example/v2"))
        self.assertIsNotNone(file("new", "https://other.example/v1"))

    def test_a_key_that_could_not_be_removed_keeps_its_owner(self):
        own = next(o for o in m.ONLINE if o.id == "custom")
        m.KEYS.mkdir(exist_ok=True)
        (m.KEYS / "custom").write_text("secret")
        self.addCleanup((m.KEYS / "custom").unlink, missing_ok=True)
        m.store.set_pref("server", "https://mine.example/v1")
        with mock.patch.object(m, "_apply", return_value=(True, "")), mock.patch.object(m, "_run", return_value=(False, "", "")), \
                mock.patch.object(m, "background", lambda work, done: done(*work())):
            m.use_online(own, "", "", "https://other.example/v1", lambda *_: None)
        self.assertFalse(m.key_fits("https://other.example/v1"))


class Errors(unittest.TestCase):
    def test_words_for_people(self):
        self.assertEqual(m._reason('error: Server returned 401: {"error"}'), "The key was not accepted")
        self.assertEqual(m._reason("could not resolve host"), "It could not be reached")


if __name__ == "__main__":
    unittest.main()
