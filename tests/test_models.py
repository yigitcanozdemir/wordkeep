"""Choosing models, without an engine, a key or the network."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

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

    def test_a_key_is_never_sent_without_encryption_across_the_internet(self):
        own = next(o for o in m.ONLINE if o.id == "custom")
        said = []
        m.use_online(own, "secret", "", "http://example.com/v1", lambda ok, why: said.append(ok))
        self.assertEqual(said, [False])
        for good in ("https://example.com/v1", "http://localhost:8080", "http://192.168.1.9:8000/v1", "http://[::1]:80"):
            self.assertTrue(m.safe_address(good), good)
        for bad in ("http://10.evil.com", "http://192.168.1.9.evil.com", "http://8.8.8.8", "ftp://localhost", "localhost", ""):
            self.assertFalse(m.safe_address(bad), bad)


class Errors(unittest.TestCase):
    def test_words_for_people(self):
        self.assertEqual(m._reason('error: Server returned 401: {"error"}'), "The key was not accepted")
        self.assertEqual(m._reason("could not resolve host"), "It could not be reached")


if __name__ == "__main__":
    unittest.main()
