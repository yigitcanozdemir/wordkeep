"""Two languages: each with a model that speaks it, its own misheard words, and a clean-up that knows which one it is."""
import importlib.util
import os
import sys
import tempfile
import tomllib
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
        self.assertEqual(languages.best("tr", BIG).title, "Whisper Turbo")
        self.assertEqual(languages.best("tr", {**BIG, "vram": 3 * 2**30}).title, "Whisper Turbo")
        self.assertIs(languages.best("hi", BIG), QWEN)
        self.assertEqual(languages.best("tr", SMALL).title, "Whisper Small")
        self.assertIs(languages.best("en", BIG), COHERE)

    def test_a_model_that_does_not_speak_it_is_refused(self):
        said = []
        with mock.patch.object(models, "_apply") as apply:
            languages.choose("en", "tr", {"en": COHERE, "tr": COHERE}, lambda ok, why: said.append((ok, why)))
        apply.assert_not_called()
        self.assertEqual(said, [(False, "Cohere 2.0 does not speak Turkish")])

    def test_a_language_picked_again_keeps_its_model(self):
        mine = next(m for m in models.LOCAL if m.name == "large-v3-turbo")
        before = (["en", "tr"], {"en": None, "tr": QWEN})  # English online
        away = languages.picks(["en", "de"], before, before[1], BIG)
        self.assertEqual(away, {"en": None, "de": languages.best("de", BIG)})
        self.assertEqual(languages.picks(["en", "tr"], before, away, BIG), before[1])
        self.assertEqual(languages.picks(["fr", "en"], before, away, BIG)["en"], COHERE)  # an online service is only for the first
        self.assertEqual(languages.picks(["en", "tr"], (["en", "tr"], {"en": COHERE, "tr": None}), {}, BIG)["tr"], None)  # untouched, whatever it is
        self.assertEqual(languages.picks(["en", None], (["en", None], {"en": mine}), {}, None), {"en": mine})

    def test_no_big_download_is_forced(self):
        turbo = languages.best("tr", BIG)
        with mock.patch.object(type(QWEN), "installed", property(lambda m: m in (QWEN, COHERE))):
            self.assertIs(languages.instead("tr", turbo), QWEN)
        with mock.patch.object(type(QWEN), "installed", property(lambda m: False)):
            small = languages.instead("tr", turbo)
            self.assertLess(small.size, turbo.size)
            self.assertIn("tr", small.speaks)
            self.assertIsNone(languages.instead("tr", small))

    def test_a_model_for_the_language_that_is_not_on(self):
        """Whichever is on, the other one keeps its model, and nothing swaps."""
        turbo, asked = next(m for m in models.LOCAL if m.name == "large-v3-turbo"), []
        with mock.patch.object(store, "pair", return_value=["en", "tr"]), mock.patch.object(store, "language", return_value="en"), \
                mock.patch.object(languages, "model", lambda code: {"en": COHERE, "tr": QWEN}[code]), \
                mock.patch.object(languages, "choose", lambda *a: asked.append(a[:3])):
            languages.use(turbo, None, "tr")
            languages.use(turbo, None)
        self.assertEqual(asked, [("en", "tr", {"en": COHERE, "tr": turbo}), ("en", "tr", {"en": turbo, "tr": QWEN})])

    def test_the_second_language_is_a_profile(self):
        c = dict(languages.profile_changes("tr", QWEN, True))
        self.assertEqual(c["profiles.wordkeep-tr.engine"], "gguf")
        self.assertEqual(c["profiles.wordkeep-tr.language"], "tr")
        self.assertTrue(c["profiles.wordkeep-tr.post_process_command"].endswith("--language tr"))


class Tidying(Base):
    """The switch stays as the person left it, whatever else they change."""
    def changes(self, first, second, chosen, on):
        store.write(store.CONFIG, '[output.post_process]\ncommand = "cleanup.py"\n' if on else "")
        self.addCleanup(store.CONFIG.unlink, missing_ok=True)
        with mock.patch.object(models, "_apply", return_value=(True, "")) as apply, mock.patch.object(models, "background", lambda work, done: done(*work())), \
                mock.patch.object(models.Local, "installed", True):
            languages.choose(first, second, chosen, lambda *_: None)
        return dict(apply.call_args.args[0])

    def test_off_stays_off_and_on_stays_on(self):
        for on in (True, False):
            store.set_languages(["en"], "en")
            c = self.changes("en", "tr", {"en": COHERE, "tr": QWEN}, on)
            self.assertEqual(bool(c["output.post_process.command"]), on)
            self.assertEqual("profiles.wordkeep-tr.post_process_command" in c, on)

    def test_a_program_the_person_set_up_themselves_stays(self):
        store.set_languages(["en"], "en")
        store.write(store.CONFIG, '[output.post_process]\ncommand = "my-own-tool"\n')
        self.addCleanup(store.CONFIG.unlink, missing_ok=True)
        self.assertIsNone(languages.tidy_now())
        self.assertNotIn("output.post_process.command", dict(languages.plain_changes("en", COHERE, None)))

    def test_a_shortcut_that_cannot_follow_brings_the_settings_back(self):
        store.set_languages(["en"], "en")
        store.write(store.CONFIG, "# before\n")
        self.addCleanup(store.CONFIG.unlink, missing_ok=True)
        said = []

        def apply(*_):
            store.write(store.CONFIG, "# after\n")
            return True, ""
        with mock.patch.object(models, "_apply", apply), mock.patch.object(models, "_restart", return_value=True), mock.patch.object(models.Local, "installed", True), \
                mock.patch.object(models, "background", lambda work, done: done(*work())), mock.patch.object(store, "_point_shortcut", return_value=False):
            languages.choose("en", "tr", {"en": COHERE, "tr": QWEN}, lambda ok, _why: said.append(ok))
        self.assertEqual((said, store.CONFIG.read_text(), store.pair()), ([False], "# before\n", ["en"]))

    def test_one_language_is_set_for_its_new_model_too(self):
        store.set_languages(["tr"], "tr")
        whisper = next(m for m in models.LOCAL if m.name == "large-v3-turbo")
        self.assertEqual(self.changes("tr", None, {"tr": whisper}, True)["whisper.language"], "tr")

    def test_online_is_said_for_the_text_too(self):
        store.set_languages(["en", "tr"], "tr")
        store.set_pref("cleanup", {"kind": "online", "service": "groq", "model": "x"})
        c = {"engine": "deepgram", "output": {"post_process": {"command": "x"}},
             "profiles": {"wordkeep-tr": {"engine": "gguf", "model": QWEN.name, "post_process_command": "x"}}}
        self.assertEqual(languages.online(c), (False, True))
        del c["profiles"]["wordkeep-tr"]["post_process_command"]
        self.assertEqual(languages.online(c), (False, False))
        store.set_languages(["en", "tr"], "en")
        self.assertEqual(languages.online(c), (True, True))


class Online(Base):
    """An online service for one language never touches the other."""
    BY = {o.id: o for o in models.ONLINE}
    LOCAL = f'engine = "cohere"\n[cohere]\nmodel = "{COHERE.name}"\n'

    def use(self, id, code, config, model="", address=""):
        store.set_languages(["en", "tr"], "en")
        store.write(store.CONFIG, config)
        self.addCleanup(store.CONFIG.unlink, missing_ok=True)
        said = []
        with mock.patch.object(models, "_apply", return_value=(True, "")) as apply, mock.patch.object(models, "background", lambda work, done: done(*work())):
            languages.use_online(self.BY[id], "", model, address, lambda ok, why: said.append((ok, why)), code)
        return said[0], *(apply.call_args.args if apply.called else ([], None))

    def test_the_second_language_gets_a_profile_and_the_engine_stays(self):
        for id, engine in (("groq", "remote"), ("soniox", "soniox")):
            (ok, _), changes, trial = self.use(id, "tr", self.LOCAL + '[output.post_process]\ncommand = "x"\n[profiles.wordkeep-tr]\nengine = "gguf"\npost_process_command = "x"\n', "a-model")
            c = dict(changes)
            self.assertTrue(ok)
            self.assertNotIn("engine", c)
            self.assertNotEqual(c.get("whisper.mode"), "remote")
            self.assertEqual((c["profiles.wordkeep-tr.engine"], c["profiles.wordkeep-tr.model"], c["profiles.wordkeep-tr.language"]), (engine, "a-model", "tr"))
            self.assertTrue(c["profiles.wordkeep-tr.post_process_command"].endswith("--language tr"))
            self.assertIn("engine", dict(trial))  # what is tried is the service, not the first language's model

    def test_a_first_language_other_than_english_is_told(self):
        store.set_languages(["tr"], "tr")
        self.assertEqual(dict(models.online_changes(self.BY["groq"], code="tr"))["whisper.language"], "tr")
        self.assertEqual(dict(models.online_changes(self.BY["deepgram"], code="tr"))["deepgram.language"], "tr")

    def test_two_that_voxtype_keeps_in_one_place_are_refused(self):
        groq = 'engine = "whisper"\n[whisper]\nmode = "remote"\nremote_provider = "groq"\n'
        self.assertFalse(self.use("openai", "tr", groq)[0][0])
        self.assertTrue(self.use("groq", "tr", groq)[0][0])
        self.assertTrue(self.use("deepgram", "tr", groq)[0][0])
        mine = 'engine = "whisper"\n[whisper]\nmode = "remote"\nremote_endpoint = "https://a.example/v1"\n'
        self.assertFalse(self.use("custom", "tr", mine, "m", address="https://b.example/v1")[0][0])
        self.assertTrue(self.use("custom", "tr", mine, "m", address="https://a.example/v1")[0][0])
        second = self.LOCAL + '[whisper]\nremote_provider = "groq"\n[profiles.wordkeep-tr]\nengine = "remote"\n'
        self.assertFalse(self.use("mistral", "en", second)[0][0])

    def test_a_language_that_is_gone_by_then_gets_nothing(self):
        store.set_languages(["en", "de"], "en")
        with self.assertRaises(ValueError):
            languages.online_plan(self.BY["groq"], "", "", "tr", None)

    def test_what_is_tried_is_what_is_used(self):
        (ok, _), changes, trial = self.use("groq", "tr", 'engine = "whisper"\n[whisper]\nmode = "remote"\nremote_provider = "groq"\nremote_model = "another"\n')
        self.assertTrue(ok)
        self.assertEqual(dict(changes)["profiles.wordkeep-tr.model"], dict(trial)["whisper.remote_model"])
        self.assertNotIn("whisper.remote_model", dict(changes))  # the first language keeps its own

    def test_it_is_shown_and_said(self):
        store.set_languages(["en", "tr"], "tr")
        c = {"engine": "cohere", "cohere": {"model": COHERE.name}, "whisper": {"remote_provider": "groq"}, "profiles": {"wordkeep-tr": {"engine": "remote"}}}
        self.assertEqual(languages.current(c), ("online", self.BY["groq"]))
        self.assertTrue(languages.online(c)[0])
        self.assertEqual(languages.current(c, "en"), ("local", COHERE))
        c["profiles"]["wordkeep-tr"] = {"engine": "whisper", "model": "small"}
        self.assertEqual(languages.current(c)[0], "local")

    def test_a_sound_is_read_where_its_language_goes(self):
        store.set_languages(["en", "tr"], "tr")
        with mock.patch.object(store, "config", return_value={"engine": "cohere", "profiles": {"wordkeep-tr": {"engine": "remote", "model": "x", "language": "tr"}}}):
            words = store.engine_words()
        self.assertEqual(words, ["@tr second None None", "--profile", "wordkeep-tr"])
        self.assertEqual(set(store.ONLINE), {o.id for o in models.ONLINE if not models.shared(o)})
        self.assertEqual(dict(models.profile_as_plain({"engine": "remote", "model": "x", "language": "tr"})),
                         {"engine": "whisper", "whisper.mode": "remote", "whisper.remote_model": "x", "whisper.language": "tr"})
        self.assertEqual(dict(models.profile_as_plain({"engine": "elevenlabs", "model": "x", "language": "tr"})),
                         {"engine": "elevenlabs", "elevenlabs.model": "x", "elevenlabs.language_code": "tr"})

    def test_a_key_in_the_settings_never_goes_to_another_server(self):
        mine = self.LOCAL + '[whisper]\nremote_api_key = "k"\nremote_endpoint = "https://a.example/v1"\n'
        for code in ("en", "tr"):
            self.assertFalse(self.use("custom", code, mine, "m", address="https://b.example/v1")[0][0])
            self.assertFalse(self.use("groq", code, mine)[0][0])
            self.assertTrue(self.use("custom", code, mine, "m", address="https://a.example/v1")[0][0])
            self.assertTrue(self.use("deepgram", code, mine)[0][0])

    def test_a_sound_never_goes_to_a_service_chosen_after_it_was_said(self):
        self.addCleanup(store.CONFIG.unlink, missing_ok=True)
        local = self.LOCAL + f'[profiles.wordkeep-tr]\nengine = "gguf"\nmodel = "{QWEN.name}"\n[profiles.wordkeep-en]\nengine = "cohere"\n'
        for now, other in (("en", "tr"), ("tr", "en")):
            store.set_languages(["en", "tr"], now)
            store.write(store.CONFIG, local)
            words = store.engine_words()
            with mock.patch.object(models, "_run", return_value=(True, "\n\nHello", "")) as run:
                for changed, pair in ((local.replace('engine = "cohere"\n[cohere]', 'engine = "deepgram"\n[cohere]').replace('engine = "gguf"', 'engine = "soniox"'), ["en", "tr"]),
                                      (local.replace('engine = "cohere"\n[cohere]', 'engine = "deepgram"\n[cohere]'), ["tr", "en"])):  # the languages changed places
                    store.set_languages(pair, now)
                    store.write(store.CONFIG, changed)
                    with self.assertRaises(RuntimeError):
                        models.transcribe("a.wav", words)
                run.assert_not_called()
                store.set_languages(["en", "tr"], other)  # swapping which one is on is fine
                store.write(store.CONFIG, local)
                self.assertEqual(models.transcribe("a.wav", words), "Hello")
                asked = run.call_args.args[0]
                self.assertFalse([w for w in asked if w.startswith("@")])
                self.assertNotEqual(asked[asked.index("-c") + 1], str(store.CONFIG))  # the copy that was looked at

    def test_an_own_server_needs_its_model_named(self):
        self.assertFalse(self.use("custom", "tr", self.LOCAL, address="https://a.example/v1")[0][0])

    def test_the_usual_model_is_said_outright(self):
        self.assertEqual(dict(self.use("groq", "tr", self.LOCAL)[1])["profiles.wordkeep-tr.model"], self.BY["groq"].model)

    def test_another_model_for_the_first_language_leaves_it(self):
        store.set_languages(["en", "tr"], "en")
        store.write(store.CONFIG, self.LOCAL + '[profiles.wordkeep-tr]\nengine = "soniox"\n')
        self.addCleanup(store.CONFIG.unlink, missing_ok=True)
        with mock.patch.object(models, "_apply", return_value=(True, "")) as apply, mock.patch.object(models, "background", lambda work, done: done(*work())), mock.patch.object(models.Local, "installed", True):
            languages.use(next(m for m in models.LOCAL if m.name == "large-v3-turbo"), lambda *_: None, "en")
        self.assertFalse([k for k, _v in apply.call_args.args[0] if k.startswith("profiles")])


class Resting(Base):
    """The models leave the memory between dictations, when the person wants that."""
    def setUp(self):
        super().setUp()
        self.pc(SMALL)

    def pc(self, pc):
        p = mock.patch.object(models, "_pc", pc)
        p.start()
        self.addCleanup(p.stop)

    def test_cohere_on_a_card_stays_a_while_and_the_others_do_not(self):
        self.pc(BIG)
        store.set_languages(["en", "tr"], "en")
        store.set_pref("rested", {})
        both = f'engine = "cohere"\n[cohere]\nmodel = "{COHERE.name}"\n[whisper]\nmodel = "x"\n[profiles.wordkeep-tr]\nengine = "whisper"\nmodel = "large-v3-turbo"\n'
        self.assertEqual(self.switch(True, both)[1], [("cohere.on_demand_loading", "false"), (models.RELEASE, "idle"), ("whisper.on_demand_loading", "true")])
        off = self.switch(False, models.released(both, True))[1]
        self.assertEqual(off, [("cohere.on_demand_loading", None), ("whisper.on_demand_loading", None), (models.RELEASE, None)])
        for theirs, kept in (('[inference]\ngpu_release = "never"\n', "true"), ("inference = { threads = 4 }\n", "true"), ("[ inference ]\nthreads = 4\n", "false")):
            store.write(store.CONFIG, theirs)
            self.assertEqual(models.rest("cohere")[0][1], kept, theirs)

    def test_the_line_voxtype_does_not_write_itself(self):
        for text in ('engine = "cohere"\n', '[inference]\nthreads = 4\n[vad]\nenabled = true\n', '[inference]  # mine', ' [ inference ]\nthreads = 4\n'):
            on = models.released(text, True)
            c = tomllib.loads(on)
            self.assertEqual(c["inference"]["gpu_release"], "idle")
            self.assertEqual({**c, "inference": 0}, {**tomllib.loads(text), "inference": 0})
            self.assertEqual(models.released(on, True), on)
            for ours in (on, on.replace(models.OURS, f"  {models.OURS} ")):  # also after a formatter
                self.assertNotIn("gpu_release", tomllib.loads(models.released(ours, False)).get("inference", {}))
        theirs = '[inference]\ngpu_release = "never"\n'
        self.assertEqual((models.released(theirs, True), models.released(theirs, False)), (theirs, theirs))

    def switch(self, on, config, start=True):
        store.set_pref("free_memory", not on)
        store.write(store.CONFIG, config)
        self.addCleanup(store.CONFIG.unlink, missing_ok=True)
        said = []
        with mock.patch.object(models, "_applied", return_value=(True, "")) as apply, mock.patch.object(models, "background", lambda work, done: done(*work())), \
                mock.patch.object(models, "_restart", return_value=True), mock.patch.object(languages.tidy, "start", side_effect=OSError("full") if start is None else lambda _m: start):
            languages.free_memory(on, lambda ok, _why: said.append(ok))
        return said[0], apply.call_args.args[0] if apply.called else []

    def test_each_engine_in_use_and_no_model_of_theirs_is_replaced(self):
        store.set_languages(["en", "tr"], "en")
        turkish = f'[profiles.wordkeep-tr]\nengine = "gguf"\nmodel = "{QWEN.name}"\n'
        self.assertEqual(self.switch(True, f'engine = "cohere"\n[cohere]\nmodel = "{COHERE.name}"\n{turkish}'),
                         (True, [("cohere.on_demand_loading", "true"), ("gguf.model", QWEN.name), ("gguf.on_demand_loading", "true")]))
        self.assertTrue(store.rests())
        own = self.switch(True, f'engine = "gguf"\n[gguf]\nmodel = "my-own.gguf"\n{turkish}')[1]
        self.assertNotIn("gguf.model", dict(own))
        kept = self.switch(True, f'engine = "cohere"\n[cohere]\nmodel = "{COHERE.name}"\n[gguf]\nmodel = "my-own.gguf"\n{turkish}')[1]
        self.assertNotIn("gguf.model", dict(kept))
        self.assertEqual(self.switch(True, 'engine = "deepgram"\n')[1], [])

    def test_off_takes_it_away_again(self):
        store.set_languages(["en"], "en")
        store.set_pref("rested", {})
        theirs = '[gguf]\non_demand_loading = false\n[whisper]\non_demand_loading = true\n'
        self.switch(True, f'engine = "gguf"\n{theirs}')
        self.switch(True, f'engine = "cohere"\n{theirs}')
        self.assertEqual(self.switch(False, f'engine = "cohere"\n{theirs}'), (True, [("gguf.on_demand_loading", "false"), ("cohere.on_demand_loading", None)]))  # Whisper was never ours
        self.assertFalse(store.rests())
        self.assertEqual(store.prefs()["rested"], {})

    def test_a_clean_up_model_that_does_not_start_with_it_brings_the_old_way_back(self):
        store.set_languages(["en"], "en")
        store.set_pref("cleanup", {"kind": "own", "model": languages.tidy.MODELS[0].name})
        self.assertFalse(self.switch(True, 'engine = "cohere"\n', start=False)[0])
        self.assertFalse(store.rests())
        with mock.patch.object(models, "put_back", return_value=True) as back:
            self.assertFalse(self.switch(True, 'engine = "cohere"\n', start=None)[0])
        back.assert_called_once()
        self.assertFalse(store.rests())

    def test_settings_that_cannot_be_written_still_bring_the_engine_back(self):
        store.set_languages(["en"], "en")
        store.set_pref("free_memory", False)
        store.write(store.CONFIG, 'engine = "cohere"\n')
        self.addCleanup(store.CONFIG.unlink, missing_ok=True)
        said = []
        with mock.patch.object(models, "_applied", return_value=(True, "")), mock.patch.object(models, "background", lambda work, done: done(*work())), \
                mock.patch.object(models, "put_back", return_value=True) as back, mock.patch.object(store, "set_pref", side_effect=OSError("full")):
            languages.free_memory(True, lambda ok, _why: said.append(ok))
        back.assert_called_once()
        self.assertEqual(said, [False])

    def test_an_ollama_model_that_stays_is_said(self):
        store.set_languages(["en"], "en")
        store.set_pref("cleanup", {"kind": "ollama", "model": "x"})
        self.addCleanup(store.set_pref, "cleanup", {"kind": "rules"})
        for gone in (True, False):
            with mock.patch.object(models, "ollama_rests", return_value=gone):
                self.assertEqual(self.switch(True, 'engine = "cohere"\n')[0], gone)

    def test_the_clean_up_model_sleeps_only_then(self):
        for on in (True, False):
            store.set_pref("free_memory", on)
            self.assertEqual("--sleep-idle-seconds" in languages.tidy.settings(languages.tidy.MODELS[0]), on)


class Reading(Base):
    def test_a_local_second_language_never_goes_where_the_first_one_goes(self):
        store.set_languages(["en", "tr"], "tr")
        with mock.patch.object(store, "config", return_value={"whisper": {"mode": "remote"}, "profiles": {"wordkeep-tr": {"engine": "whisper", "model": "small", "language": "tr"}}}):
            self.assertEqual(store.engine_words()[:3], ["@tr second here", "--whisper-mode", "local"])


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

    def test_a_desktop_that_refuses_keeps_the_language(self):
        store.set_languages(["en", "tr"], "en")
        with mock.patch.object(store, "state", return_value="idle"), mock.patch.object(store, "_point_shortcut", return_value=False):
            self.assertFalse(store.swap())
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
        before = store.TERMS.read_text(), (store.TERMS.parent / "terms.tr.txt").read_text()
        store.bring_back(store.remove_name("Figma Pro"))
        self.assertEqual((store.TERMS.read_text(), (store.TERMS.parent / "terms.tr.txt").read_text()), before)
        store.remove_name("Figma Pro")
        self.assertNotIn("Figma", store.TERMS.read_text() + (store.TERMS.parent / "terms.tr.txt").read_text())

    def test_reading_aloud_is_careful_without_a_word_list(self):
        store.set_languages(["en", "tr"], "tr")
        self.assertEqual(learn.heard("Dün {} hakkında konuştuk.", "Dün doktor hakkında konuştuk.", "Docker"), "doktor")
        self.assertEqual(learn.keep("Postgres", ["posgires"]), 0)
        self.assertEqual(learn.keep("Postgres", ["posgires"], "a database"), 1)
        self.assertIn("posgires?", (store.TERMS.parent / "terms.tr.txt").read_text())

    def test_a_round_keeps_its_language_when_it_is_swapped(self):
        store.set_languages(["en", "tr"], "en")
        self.assertEqual(learn.heard("Dün {} hakkında konuştuk.", "Dün Ilık hakkında konuştuk.", "Docker", "tr"), "ılık")
        self.assertEqual(learn.keep("docker", ["dokır"], "containers", "tr"), 1)
        self.assertEqual((store.TERMS.parent / "terms.tr.txt").read_text(), "Docker = dokır?\n")
        self.assertEqual(store.names(), {"Docker": ["dokker"], "Postgres": []})

    def test_taught_in_turkish_letters(self):
        store.set_languages(["en", "tr"], "tr")
        self.assertEqual(store.teach("Docker", "Ilık")[1], "ılık")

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

    def test_a_taught_word_is_not_its_dotted_twin(self):
        fix = [("ilik", "Docker")]
        self.assertEqual(self.c.apply_fixes("ılık su, Ilık su", fix), "ılık su, Ilık su")
        self.assertEqual(self.c.apply_fixes("ilik ve İlik", fix), "Docker ve Docker")

    def test_a_removed_name_is_not_written_any_more(self):
        (store.TERMS.parent / "terms.tr.txt").write_text("Figma = fikma\n")
        self.assertEqual(self.c.load_terms()[1:], ([], []))

    def test_signs_on_letters_count(self):
        hindi = cleanup("hi")
        self.assertEqual(hindi.merge("यह दिन है", "यह दान है", set()), "यह दिन है")
        self.assertEqual(hindi.apply_fixes("दिन", [("द", "Docker"), ("दि", "Docker")]), "दिन")
        self.assertEqual(hindi.apply_fixes("प्रतिदिन दिन", [("दिन", "Docker")]), "प्रतिदिन Docker")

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
