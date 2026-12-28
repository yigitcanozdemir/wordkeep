"""Wordkeep's own clean-up model: what is downloaded is checked, and the clean-up reaches it over a private socket."""
import hashlib
import http.server
import json
import os
import socketserver
import sys
import tempfile
import time
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
_home = tempfile.TemporaryDirectory()
os.environ["HOME"] = _home.name
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "cleanup")]
import cleanup  # noqa: E402
import store  # noqa: E402
import tidy  # noqa: E402

CONTENT = os.urandom(3 * 2**20 + 7)


class Files(http.server.BaseHTTPRequestHandler):
    asked = []

    def do_GET(self):
        begin = int((self.headers.get("Range") or "bytes=0-")[6:-1])
        Files.asked.append(begin)
        self.send_response(206 if begin else 200)
        self.send_header("Content-Length", str(len(CONTENT) - begin))
        self.end_headers()
        self.wfile.write(CONTENT[begin:])

    def log_message(self, *_):
        pass


class Fetch(unittest.TestCase):
    def setUp(self):
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Files)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close()))
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.to = Path(self.folder.name) / "models/a.gguf"
        self.file = tidy.File(f"http://127.0.0.1:{self.server.server_port}/a", len(CONTENT), hashlib.sha256(CONTENT).hexdigest())
        Files.asked.clear()

    def test_the_file_arrives_and_progress_is_told(self):
        seen = []
        tidy.fetch(self.file, self.to, seen.append, lambda: False)
        self.assertEqual(self.to.read_bytes(), CONTENT)
        self.assertEqual(seen[-1], len(CONTENT))

    def test_it_goes_on_where_it_stopped(self):
        with self.assertRaises(tidy.Stopped):
            tidy.fetch(self.file, self.to, lambda _n: None, iter([False, True]).__next__)
        self.assertFalse(self.to.exists())
        tidy.fetch(self.file, self.to, lambda _n: None, lambda: False)
        self.assertEqual(Files.asked, [0, 2**20])
        self.assertEqual(self.to.read_bytes(), CONTENT)

    def test_a_wrong_fingerprint_is_never_kept(self):
        self.file.sha256 = "0" * 64
        with self.assertRaisesRegex(OSError, "damaged"):
            tidy.fetch(self.file, self.to, lambda _n: None, lambda: False)
        self.assertEqual(list(self.to.parent.iterdir()), [])


class Offer(unittest.TestCase):
    def test_everything_is_pinned(self):
        for f in (tidy.ENGINE, *tidy.MODELS):
            self.assertTrue(f.url.startswith("https://"))
            self.assertRegex(f.sha256, r"^[0-9a-f]{64}$")
            self.assertNotIn("/main/", f.url)

    def test_no_network_port(self):
        unit = tidy.settings(tidy.MODELS[0])
        self.assertIn("--host %t/wordkeep/tidy.sock", unit)
        self.assertNotIn("--port", unit)
        self.assertNotIn("AF_INET", unit)

    def test_it_does_not_outlive_the_package(self):
        for installed in (True, False):
            with mock.patch.object(store, "INSTALLED", installed):
                self.assertEqual("ConditionPathExists=/usr/lib/wordkeep\n" in tidy.settings(tidy.MODELS[0]), installed)

    def test_a_model_that_does_not_start_changes_nothing(self):
        store.PREFS.parent.mkdir(parents=True, exist_ok=True)
        store.set_pref("cleanup", {"kind": "rules"})
        with mock.patch.object(tidy, "start", return_value=False), mock.patch.object(tidy, "stop") as stop, \
                mock.patch.object(tidy.models, "background", lambda work, done: done(*work())):
            said = []
            tidy.use(tidy.MODELS[0], lambda ok, why: said.append(ok))
        stop.assert_called_once()
        self.assertEqual((said, store.prefs()["cleanup"]), ([False], {"kind": "rules"}))


class Talking(unittest.TestCase):
    def test_the_clean_up_asks_over_the_private_socket(self):
        asked = []

        class Answer(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                asked.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                body = json.dumps({"choices": [{"message": {"content": " So I agree. "}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def address_string(self):
                return "socket"

            def log_message(self, *_):
                pass
        with tempfile.TemporaryDirectory() as run:
            os.mkdir(f"{run}/wordkeep")
            with socketserver.ThreadingUnixStreamServer(f"{run}/wordkeep/tidy.sock", Answer) as server, \
                    mock.patch.dict(os.environ, XDG_RUNTIME_DIR=run), mock.patch.object(cleanup, "CHOICE", {"kind": "own", "model": "x"}):
                threading.Thread(target=server.serve_forever, daemon=True).start()
                self.assertEqual(cleanup.ask("so um I agree", ["Maya"]), "So I agree.")
                server.shutdown()
        self.assertEqual(asked[0]["messages"][-1]["content"], "so um I agree")
        self.assertFalse(asked[0]["chat_template_kwargs"]["enable_thinking"])


class FirstStart(unittest.TestCase):
    def setUp(self):
        store.PREFS.parent.mkdir(parents=True, exist_ok=True)

    def test_what_fits_beside_the_speech_model(self):
        for gb, titles in ((0, ["Qwen3.5 2B"]), (5.997, ["Ministral 3 3B", "Qwen3.5 2B"]), (7.996, ["Qwen3.5 4B", "Ministral 3 3B", "Qwen3.5 2B"]), (24, ["Gemma 4 E4B", "Qwen3.5 4B", "Ministral 3 3B", "Qwen3.5 2B"])):
            pc = {"vram": int(gb * 2**30)}
            self.assertEqual([m.title for m in tidy.fits(pc)], titles)
            best = tidy.best(pc)
            self.assertEqual(best and best.title, titles[0] if gb > 7 else None)

    def get(self, during_download=lambda: None, ok=True, during_start=lambda: None):
        """Gets a model while the person does something else. Returns what was started and what was said."""
        started, said = [], []
        with mock.patch.object(tidy, "Download", lambda _m, done: (during_download(), done(ok, "" if ok else "no"))), mock.patch.object(tidy, "PROGRAM", Path("/none")), \
                mock.patch.object(tidy, "start", side_effect=lambda m: started.append(m) or during_start() or True), mock.patch.object(tidy, "stop", return_value=True), \
                mock.patch.object(tidy.models, "let_go"), mock.patch.object(tidy.models, "background", lambda work, done: done(*work())):
            tidy.get(tidy.MODELS[0], lambda *how: said.append(how))
        return started, said

    def test_the_model_is_used_when_it_is_here(self):
        store.set_pref("cleanup", {"kind": "rules"})
        self.assertEqual(self.get(), ([tidy.MODELS[0]], [(True, "")]))
        self.assertEqual(store.prefs()["cleanup"]["model"], tidy.MODELS[0].name)

    def test_a_download_that_failed_is_still_wanted(self):
        self.assertEqual(self.get(ok=False), ([], [(False, "no")]))
        self.assertIs(tidy.wanted(), tidy.MODELS[0])

    def test_a_choice_made_meanwhile_stays(self):
        other = {"kind": "ollama", "model": "x"}
        self.assertEqual(self.get(during_download=lambda: tidy.choose(other)), ([], [(False, "")]))
        self.assertEqual(store.prefs()["cleanup"], other)
        late = threading.Thread(target=tidy.choose, args=(other,))  # it waits for the switch that is going on, and comes last
        self.get(during_start=lambda: late.start() or time.sleep(.05))
        late.join()
        self.assertEqual((store.prefs()["cleanup"], tidy.wanted()), (other, None))

    def test_a_model_from_an_earlier_install_is_not_downloaded_again(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(tidy, "PROGRAM", Path(d) / "none"), mock.patch.object(tidy, "install_engine") as engine, \
                mock.patch.object(tidy, "fetch") as fetch, mock.patch.object(tidy.GLib, "idle_add", lambda f: f()):
            m = tidy.Model("A", "", "", "", "a/b", "c", "a.gguf", 1, "")
            m.file = Path(d) / "a.gguf"
            m.file.touch()
            ended = threading.Event()
            tidy.Download(m, lambda *_: ended.set())
            self.assertTrue(ended.wait(5))
        self.assertEqual((engine.called, fetch.called), (True, False))


class Engine(unittest.TestCase):
    def test_two_models_at_once_get_the_engine_once(self):
        with tempfile.TemporaryDirectory() as d:
            program, seen = Path(d) / "llama-server", []

            def install(*_):
                seen.append(1)
                time.sleep(.05)
                program.touch()
            with mock.patch.object(tidy, "PROGRAM", program), mock.patch.object(tidy, "_install_engine", install):
                both = [threading.Thread(target=tidy.install_engine, args=(None, None)) for _ in range(2)]
                for t in both:
                    t.start()
                for t in both:
                    t.join()
            self.assertEqual(len(seen), 1)


if __name__ == "__main__":
    unittest.main()
