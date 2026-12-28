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
        self.assertEqual(self.pick(6141 / 1024, 8, 16), "cohere-transcribe-2.0-Q8_0.gguf")  # sold as 6 GB
        self.assertEqual(self.pick(4, 8, 16), "cohere-transcribe-2.0-nano-Q8_0.gguf")
        self.assertEqual(self.pick(0, 4, 8), "small.en")
        self.assertEqual(self.pick(0, 2, 4), "base.en")

    def test_every_suggestion_can_be_downloaded(self):
        names = {x.name for x in m.LOCAL}
        for pc in ((24, 16, 64), (0, 8, 16), (0, 4, 8), (0, 2, 4)):
            self.assertIn(self.pick(*pc), names)


class Cards(unittest.TestCase):
    def look(self, seen, smi=None):
        """What computer() says when Vulkan and NVIDIA's own tool answer like this."""
        with mock.patch.object(m, "cards", return_value=[(m.short_name(n), k, int(gb * GB)) for n, k, gb in seen]), mock.patch.object(m.shutil, "which", return_value=smi), \
                mock.patch.object(m.subprocess, "run", return_value=mock.Mock(stdout=smi or "")), mock.patch.object(m.glob, "glob", return_value=[]):
            pc = m.computer()
        return pc["gpu"], pc["vram"] / GB

    def test_a_laptop_with_the_free_driver_has_its_card(self):
        both = [("Intel(R) Iris(R) Xe Graphics (ADL GT2)", "built in", 15), ("NVIDIA GeForce RTX 3060 Laptop GPU (NVK GA106)", "card", 6)]
        self.assertEqual(self.look(both), ("RTX 3060 Laptop GPU", 6))
        self.assertEqual(self.look([("AMD Radeon RX 7900 XTX (RADV NAVI31)", "card", 24)]), ("Radeon RX 7900 XTX", 24))
        self.assertEqual(self.look([("Intel(R) Arc(TM) A770 Graphics (DG2)", "card", 16)]), ("Intel Arc A770 Graphics", 16))

    def test_graphics_in_the_processor_are_no_card(self):
        self.assertEqual(self.look([("AMD Radeon 780M Graphics (RADV PHOENIX)", "built in", 8)]), (None, 0))
        self.assertEqual(self.look([]), (None, 0))

    def test_nvidias_own_tool_is_asked_first(self):
        self.assertEqual(self.look([("no", "card", 99)], "NVIDIA GeForce RTX 3090 Ti, 24564\n")[0], "RTX 3090 Ti")

    def test_the_memory_in_use_is_not_that_of_another_chip(self):
        with mock.patch.object(m, "_run", return_value=(False, "", "")), mock.patch.object(m, "tidy", return_value={"kind": "rules"}), \
                mock.patch.object(m.glob, "glob", return_value=["/a"]), mock.patch.object(m.Path, "read_text", return_value="5"):
            self.assertIsNone(m.memory({"gpu": "RTX 3060 Laptop GPU", "vram": 6 * GB}))
            self.assertEqual(m.memory({"gpu": "Radeon RX 7900 XTX", "vram": 6 * GB})["used"], 5)

    def test_a_driver_that_fails_is_no_card(self):
        with mock.patch.object(m.subprocess, "run", return_value=mock.Mock(stdout="")):
            self.assertEqual(m.cards(), [])


class CardName(unittest.TestCase):
    def test_long_names_keep_whole_words(self):
        for gpu, lines in (("RTX 3090 Ti", ("RTX", "3090", "Ti")), ("RTX 4070 Ti SUPER", ("RTX", "4070", "Ti SUPER")), ("RTX 4090 Laptop GPU", ("RTX", "4090", "Laptop")),
                           ("RTX PRO 6000 Blackwell Workstation Edition", ("RTX PRO", "6000", "Blackwell")), ("RTX 2000 Ada Generation", ("RTX", "2000", "Ada")),
                           ("Tesla V100-SXM2-32GB", ("Tesla", "V100", "")), ("Quadro RTX 5000 with Max-Q Design", ("Quadro", "5000", "Max-Q")),
                           ("GTX 1660 SUPER", ("GTX", "1660", "SUPER")), ("TITAN RTX", ("", "TITAN", "RTX")), ("AMD graphics", ("", "AMD", "graphics")),
                           ("Radeon RX 7900 XTX", ("Radeon RX", "7900", "XTX")), ("RTX 3060 Laptop GPU", ("RTX", "3060", "Laptop"))):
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
            named = dict(m.online_changes(o, key=m.KEYS / "x")).get("whisper.remote_api_key_file")
            self.assertEqual(named, str(m.KEYS / "x") if o.id == "custom" else None, o.id)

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


class OllamaRests(unittest.TestCase):
    def test_only_an_ollama_that_is_not_there_counts_as_done(self):
        for trouble, good in ((m.urllib.error.URLError(ConnectionRefusedError()), True), (TimeoutError(), False), (m.urllib.error.URLError("busy"), False)):
            with mock.patch.object(m.urllib.request, "build_opener") as opener:
                opener.return_value.open.side_effect = trouble
                self.assertEqual(m.ollama_rests("x"), good)


class MemoryUse(unittest.TestCase):
    def test_what_other_programs_run_is_not_counted_as_the_clean_up(self):
        apps = "3000, /data/wordkeep-models/llama-b1/llama-server\n14000, /usr/local/lib/ollama/llama-server\n4000, /usr/lib/voxtype/voxtype-vulkan\n"
        answers = lambda args, **_: (True, apps if "compute-apps" in args[1] else "22000\n", "")  # noqa: E731
        for kind, mb in (("own", 3000), ("ollama", 14000), ("online", 0), ("rules", 0)):
            with mock.patch.object(m, "_run", answers), mock.patch.object(m, "tidy", return_value={"kind": kind}):
                now = m.memory({"vram": 24 * GB})
            self.assertEqual((now["speech"], now["tidy"], now["used"]), (4000 * 2**20, mb * 2**20, 22000 * 2**20), kind)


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

    def test_every_server_has_its_own_key(self):
        own = next(o for o in m.ONLINE if o.id == "custom")
        self.addCleanup(lambda: [f.unlink() for f in m._own_keys()])

        def use(key, address, works=True):
            """The key the engine is told to use there, or None."""
            seen = []

            def apply(changes, _test):
                file = dict(changes)["whisper.remote_api_key_file"]
                seen.append(Path(file).read_text() if file else None)
                return works, "refused " + key
            with mock.patch.object(m, "_apply", apply), mock.patch.object(m, "background", lambda work, done: done(*work())):
                m.use_online(own, key, "", address, lambda ok, why: seen.append(why))
            return seen
        self.assertEqual(use("one", "https://mine.example/v1")[0], "one")
        self.assertEqual(use("", "https://mine.example/v2")[0], "one")
        self.assertEqual(use("two", "https://mine.example/v1", works=False), ["two", "refused …"])
        self.assertEqual(use("", "https://mine.example/v1")[0], "one")
        self.assertIsNone(use("", "https://other.example/v1", works=False)[0])
        self.assertIsNone(use("", "https://mine.example:8443/v1")[0])
        self.assertFalse(m.has_key(own))  # the server before is not used any more
        use("three", "https://other.example/v1")
        self.assertEqual([f.stat().st_mode & 0o777 for f in m._own_keys()], [0o600])


class Errors(unittest.TestCase):
    def test_words_for_people(self):
        self.assertEqual(m._reason('error: Server returned 401: {"error"}'), "The key was not accepted")
        self.assertEqual(m._reason("could not resolve host"), "It could not be reached")


if __name__ == "__main__":
    unittest.main()
