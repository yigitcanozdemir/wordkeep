"""Moving the models: nothing is deleted before the new place works."""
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
import place  # noqa: E402


class Move(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="wordkeep-place"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.base))
        self.links = {"speech": self.base / "usual/speech", "tidy": self.base / "usual/tidy/models"}
        (self.links["speech"] / "deep").mkdir(parents=True)
        (self.links["speech"] / "a.gguf").write_text("aaa")
        (self.links["speech"] / "deep/b.bin").write_text("bb")
        self.disk = self.base / "disk"
        self.disk.mkdir()
        for p in (mock.patch.object(place, "LINKS", self.links), mock.patch.object(place.models, "MODELS", self.links["speech"]), mock.patch.object(place.store, "state", return_value="idle")):
            p.start()
            self.addCleanup(p.stop)

    def move(self, to, works=True):
        with mock.patch.object(place, "_works", return_value=works):
            return place.move(to, lambda _part: None)

    def seen(self):
        return sorted(str(f.relative_to(self.links["speech"])) for f in self.links["speech"].rglob("*") if f.is_file())

    def test_there_and_on_to_another_place(self):
        self.assertEqual(self.move(self.disk), (True, ""))
        self.assertEqual(self.seen(), ["a.gguf", "deep/b.bin"])
        self.assertEqual(place.now()[0], self.disk / "Wordkeep models/speech")
        self.assertFalse(self.links["speech"].with_name("speech.before").exists())
        self.assertTrue(self.links["tidy"].is_dir())
        self.assertFalse(self.move(self.disk)[0])  # already there
        other = self.base / "other"
        other.mkdir()
        self.assertTrue(self.move(other)[0])
        self.assertEqual(self.seen(), ["a.gguf", "deep/b.bin"])
        self.assertFalse((self.disk / "Wordkeep models/speech").exists())

    def test_nothing_changes_when_it_does_not_work_there(self):
        self.assertFalse(self.move(self.disk, works=False)[0])
        self.assertFalse(self.links["speech"].is_symlink())
        self.assertEqual(self.seen(), ["a.gguf", "deep/b.bin"])
        self.assertEqual(list(self.disk.iterdir()), [])

    def test_across_disks_it_is_copied(self):
        with mock.patch.object(place.os, "link", side_effect=OSError):
            self.assertTrue(self.move(self.disk)[0])
        self.assertEqual((self.links["speech"] / "a.gguf").read_text(), "aaa")

    def test_files_of_others_in_the_new_folder_stay(self):
        there = self.disk / "Wordkeep models/speech"
        there.mkdir(parents=True)
        (there / "a.gguf").write_text("something else")
        self.assertFalse(self.move(self.disk)[0])
        self.assertEqual((there / "a.gguf").read_text(), "something else")
        self.assertEqual(self.seen(), ["a.gguf", "deep/b.bin"])

    def test_a_disk_that_is_not_connected(self):
        self.move(self.disk)
        os.rename(self.disk, self.base / "away")
        self.assertIsNone(place.now()[1])
        self.assertFalse(self.move(self.base)[0])

    def test_not_into_itself(self):
        self.assertFalse(self.move(self.links["speech"] / "deep")[0])


if __name__ == "__main__":
    unittest.main()
