#!/usr/bin/python3
"""Does this Voxtype version still do everything Wordkeep needs? Run it before a new version is offered to people.

Usage: scripts/engine.py [path to voxtype]      (about a minute; needs one downloaded model, PipeWire and pactl)

It starts a second Voxtype with its own home, settings and runtime folder, and plays a public-domain recording
into a silent virtual microphone. Your own Voxtype, microphone, settings and history are not touched.
Not covered: pasting into another app. Try that by hand.
"""
import difflib
import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import wave
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
REAL_HOME = Path.home()
VOXTYPE = str(Path(sys.argv[1]).resolve()) if len(sys.argv) > 1 else shutil.which("voxtype") or str(REAL_HOME / ".local/bin/voxtype")
SPEECH = ("https://raw.githubusercontent.com/ggml-org/whisper.cpp/b0a11594aec50892a02cd8d129eee2dfe93a8bb8/samples/jfk.wav", "59dfb9a4acb36fe2a2affc14bacbee2920ff435cb13cc314a08c13f66ba7860e")
SAID = "and so my fellow americans ask not what your country can do for you ask what you can do for your country"
SINK = f"wordkeep-test-{os.getpid()}"
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'ok  ' if ok else 'FAIL'} {name}{f'  ({detail})' if detail else ''}", flush=True)


def words(t):
    return re.sub(r"[^\w\s]", "", t.lower()).split()


def right(text, said):
    a, b = words(said), words(text)
    same = sum(m.size for m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks())
    return same / max(len(a), len(b), 1)


def speech():
    f = Path(os.environ.get("XDG_CACHE_HOME", REAL_HOME / ".cache")) / "wordkeep-test" / "jfk.wav"
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(SPEECH[0], timeout=30) as r:
            f.write_bytes(r.read())
    if hashlib.sha256(f.read_bytes()).hexdigest() != SPEECH[1]:
        f.unlink()
        sys.exit("The test recording is not the one expected")
    return f


class Server(http.server.BaseHTTPRequestHandler):
    """Stands in for an online service: takes one key, answers one sentence."""
    seen = []

    def do_POST(self):
        self.rfile.read(int(self.headers.get("content-length", 0)))
        good = self.headers.get("authorization") == "Bearer good"
        Server.seen.append((self.path, good))
        body = json.dumps({"text": "Hello from the test server."} if good else {"error": {"message": "Invalid API Key"}}).encode()
        self.send_response(200 if good else 401)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


def lives_in(process, home):
    try:
        return f"HOME={home}".encode() in (process / "environ").read_bytes().split(b"\0") and "voxtype" in os.readlink(process / "exe")
    except OSError:
        return False


def main():
    wav = speech()
    tmp = Path(tempfile.mkdtemp(prefix="wordkeep-engine-"))
    home, run = tmp / "home", tmp / "run"
    models = Path(os.environ.get("XDG_DATA_HOME", REAL_HOME / ".local/share")) / "voxtype/models"
    real_run = os.environ["XDG_RUNTIME_DIR"]
    for d in (home / ".config/voxtype", home / ".local/share/voxtype", home / ".local/bin", run, tmp / "bin"):
        d.mkdir(parents=True)
    run.chmod(0o700)
    (home / ".local/share/voxtype/models").symlink_to(models)
    (run / "pipewire-0").symlink_to(Path(real_run) / "pipewire-0")
    # The app restarts the engine through systemctl. Here that word means the second engine, never the person's own.
    (tmp / "bin/systemctl").write_text(f'''#!/bin/sh
case "$2" in
restart) [ -f {tmp}/pid ] && kill "$(cat {tmp}/pid)" 2>/dev/null; sleep .3; rm -f {run}/voxtype/state
    export DBUS_SESSION_BUS_ADDRESS=unix:path=/nonexistent  # no icons or messages on the real desktop
    setsid {VOXTYPE} -q daemon >>{tmp}/daemon.log 2>&1 & echo $! >{tmp}/pid ;;
is-active) kill -0 "$(cat {tmp}/pid)" 2>/dev/null && echo active || echo failed ;;
esac
''')
    (tmp / "bin/systemctl").chmod(0o755)
    (tmp / "bin/voxtype").symlink_to(VOXTYPE)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    sink = subprocess.run(["pactl", "load-module", "module-null-sink", f"sink_name={SINK}"], capture_output=True, text=True, check=True).stdout.strip()
    real = dict(os.environ)
    for k in [k for k in os.environ if k.startswith("VOXTYPE_") and k not in ("VOXTYPE_LIB", "VOXTYPE_GGUF_WORKER")]:
        del os.environ[k]
    os.environ.update(HOME=str(home), XDG_RUNTIME_DIR=str(run), XDG_CONFIG_HOME=str(home / ".config"), XDG_DATA_HOME=str(home / ".local/share"),
                      XDG_STATE_HOME=str(tmp / "state"), PATH=f"{tmp}/bin:{os.environ['PATH']}", PULSE_SERVER=f"unix:{real_run}/pulse/native",
                      PULSE_SOURCE=f"{SINK}.monitor", PIPEWIRE_NODE=SINK, PIPEWIRE_ALSA=f'{{ target.object = "{SINK}" stream.capture.sink = true }}')
    try:
        tests(home, run, wav, f"http://127.0.0.1:{server.server_port}/v1")
    finally:
        if (tmp / "pid").exists():
            pid = (tmp / "pid").read_text().strip()
            subprocess.run(["kill", pid], capture_output=True)
            subprocess.run(["timeout", "10", "tail", f"--pid={pid}", "-f", "/dev/null"])  # it writes into the folder until it ends
        subprocess.run(["pactl", "unload-module", sink], env=real)
        if not all(results) and (tmp / "daemon.log").exists():
            print("--- engine log\n" + (tmp / "daemon.log").read_text()[-1500:])
        shutil.rmtree(tmp)
    print(f"\n{sum(results)} of {len(results)} passed with {version}")
    return 0 if all(results) else 1


version = ""


def tests(home, run, wav, address):
    global version

    def vox(*args, text=None, timeout=60):
        return subprocess.run([VOXTYPE, *args], input=text, capture_output=True, text=True, timeout=timeout)
    version = vox("--version").stdout.strip()
    conf = home / ".config/voxtype/config.toml"
    conf.write_text('engine = "whisper"\nstate_file = "auto"\n\n[hotkey]\nenabled = false\n\n[audio]\ndevice = "default"\nsample_rate = 16000\n'
                    'max_duration_secs = 60\n\n[whisper]\nmodel = "base.en"\n\n[output]\nmode = "paste"\n\n[output.notification]\non_transcription = false\n\n'
                    '[history]\nenabled = true\n\n[tray]\nenabled = false\n')
    sys.path.insert(0, str(ROOT / "app"))
    sys.dont_write_bytecode = True
    import models
    import store
    if str(store.HOME) != str(home):
        sys.exit("The test home was not used")

    # what the app reads
    known = {m["name"] for e in json.loads(vox("info", "models", "--json").stdout)["engines"].values() for m in e["models"] if m.get("downloadable", True)}
    gone = [m.name for m in models.LOCAL if m.name not in known]
    check("every model on the Models page can be downloaded", not gone, ", ".join(gone))
    keys = {k["id"] for k in json.loads(vox("keys", "status", "--json").stdout)}
    gone = [o.id for o in models.ONLINE if o.id not in keys]
    check("every online service takes a key", not gone, ", ".join(gone))
    before = conf.read_text()
    bad = [k for o in models.ONLINE for k, v in models.online_changes(o, "x" if o.model is not None else "", address, True) if v is not None and vox("config", "set", k, v).returncode]
    bad += [k for k, v in (("audio.max_duration_secs", "900"), ("output.restore_clipboard", "true"), ("history.retention_days", "30"), ("history.enabled", "true"),
                           ("output.post_process.command", "cat")) if vox("config", "set", k, v).returncode]
    check("every setting the app writes is accepted", not bad, ", ".join(bad))
    conf.write_text(before)

    # switching to a model on this computer, the way the app does it
    have = [m for m in models.LOCAL if m.installed]
    if not have:
        sys.exit("Download a model first: voxtype setup --download --model base.en")
    m = have[0]
    start = time.monotonic()
    ok, why = models._apply([("engine", m.engine), (f"{m.engine}.model", m.name), ("whisper.mode", "local")], False)
    check(f"switches to {m.title}", ok and models.current()[1] is m, why or f"{time.monotonic() - start:.1f} s")

    # a real dictation
    def dictate(sound, seconds, *profile):
        out = run / "out.txt"
        out.unlink(missing_ok=True)
        vox("record", "start", *profile, f"--file={out}")
        t = time.monotonic()
        while store.state() != "recording" and time.monotonic() - t < 3:
            time.sleep(.02)
        live = store.state()
        time.sleep(.3)
        if sound:
            subprocess.run(["pw-play", "--target", SINK, str(sound)], timeout=seconds + 10)
        else:
            time.sleep(seconds)
        time.sleep(.3)
        t = time.monotonic()
        vox("record", "stop")
        while store.state() != "idle" and time.monotonic() - t < 60:
            time.sleep(.03)
        took = time.monotonic() - t
        time.sleep(.2)
        return live, (out.read_text().strip() if out.exists() else ""), took
    live, text, took = dictate(wav, 11)
    check("says when it is listening", live == "recording", live)
    check("hears the words", right(text, SAID) >= .95, f"{right(text, SAID):.0%} right")
    check("is quick", took < 5, f"11 s of speech in {took:.1f} s")
    said = store.dictations()
    check("writes the history the app reads", len(said) == 1 and right(said[0].text, SAID) >= .95 and 9 < said[0].seconds < 14)
    if said:
        vox("history", "correct", said[0].id, "--", "A corrected text.")
        check("keeps a correction", store.dictations()[0].text == "A corrected text.")
        vox("history", "delete", said[0].id)
        check("deletes a dictation", not store.dictations())
    ok, why = models._apply([("history.enabled", "false"), ("audio.keep_failed_recordings", "false"), ("output.keep_undelivered_text", "false")], False)
    text = dictate(wav, 11)[1]
    left = [f for end in ("*.wav", "*.txt") for f in Path(os.environ["XDG_STATE_HOME"]).rglob(end)]
    check("keeps nothing while saving is off", ok and right(text, SAID) > .9 and not store.dictations() and not left, why)
    models._apply([("history.enabled", "true")], False)
    quiet = run / "quiet.wav"
    with wave.open(str(quiet), "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", ""))
        w.writeframes(bytes(2 * 16000 * 4))
    check("writes nothing for silence", not dictate(quiet, 4)[1])
    long = run / "long.wav"
    with wave.open(str(wav)) as r, wave.open(str(long), "wb") as w:
        w.setparams(r.getparams())
        w.writeframes(r.readframes(r.getnframes()) * 20)
    t = time.monotonic()
    text = vox("transcribe", str(long), timeout=120).stdout
    text = text[text.lower().find("and so"):]
    check("does not loop or stop in a long recording", .93 <= len(words(text)) / (len(words(SAID)) * 20) <= 1.05, f"220 s in {time.monotonic() - t:.1f} s")

    def held():
        """What the second engine and its helpers hold, in MB: (on the graphics card, in the computer's memory)."""
        ours, rows = {p.name for p in Path("/proc").iterdir() if p.name.isdigit() and lives_in(p, home)}, []
        if shutil.which("nvidia-smi"):
            rows = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.splitlines()
        card = sum(int(mb) for pid, _, mb in (r.partition(",") for r in rows) if pid.strip() in ours and mb.strip().isdigit())
        return card, sum(int(re.search(r"VmRSS:\s+(\d+)", Path(f"/proc/{p}/status").read_text())[1]) for p in ours) // 1024
    before = held()
    where = 0 if before[0] else 1  # without a card the model is in the ordinary memory
    ok, why = models._apply([(f"{m.engine}.on_demand_loading", "true")], False)
    text, again = dictate(wav, 11)[1], dictate(wav, 11)[1]
    time.sleep(1)
    after = held()
    check("frees the memory between dictations and still hears the words", ok and min(right(text, SAID), right(again, SAID)) >= .95 and after[where] < before[where] / 2, why or f"{before[where]} MB before, {after[where]} MB after")
    models._apply([(f"{m.engine}.on_demand_loading", None)], False)

    # five more minutes in the memory, here 15 seconds. They have to be longer than the recording
    cohere = next((x for x in have if x.engine == "cohere"), None)
    longer = models.rest("cohere")
    if cohere and before[0] and len(longer) > 1:  # not on a small card
        ok, why = models._apply([("engine", "cohere"), ("cohere.model", cohere.name), *longer], False)
        conf.write_text(conf.read_text().replace(models.OURS, f"{models.OURS}\ngpu_idle_secs = 15"))
        ok = ok and models._restart()
        text, stays = dictate(wav, 11)[1], held()[0]
        time.sleep(17)
        gone, again = held()[0], dictate(wav, 11)[1]
        check("keeps Cohere a while after a dictation, then frees the memory", ok and min(right(text, SAID), right(again, SAID)) >= .95 and stays > 300 and gone < stays / 4, why or f"{stays} MB, then {gone} MB")
        models._apply([("engine", m.engine), (f"{m.engine}.model", m.name), ("cohere.on_demand_loading", None), (models.RELEASE, None)], False)

    # an online service, with a wrong and a right key
    own = next(o for o in models.ONLINE if o.id == "custom")

    def online(key):
        got, there = [], threading.Event()
        real_background = models.background
        models.background = lambda work, done: (got.append(work()), there.set())
        try:
            models.use_online(own, key, "test", address, None)
        finally:
            models.background = real_background
        return got[0]
    before = conf.read_text()
    ok, why = online("wrong")
    check("refuses a wrong key and changes nothing", not ok and conf.read_text() == before and not models.has_key(own), why)
    ok, why = online("good")
    check("switches to an online service", ok and models.current()[1] is own, why)
    check("keeps the key private", models.has_key(own) and models._own_keys()[0].stat().st_mode & 0o77 == 0 and "good" not in conf.read_text())
    check("dictates through it", dictate(wav, 11)[1].startswith("Hello from the test server"))

    # a service for the second language only
    import languages
    store.set_pref("languages", {"pair": ["en", "tr"], "now": "en"})
    models._apply([("engine", m.engine), (f"{m.engine}.model", m.name), ("whisper.mode", "local")], False)
    got = []
    with mock.patch.object(models, "background", lambda work, then: then(*work())):
        languages.use_online(own, "", "test", address, lambda *a: got.append(a), "tr")
    ok, why = got[0]
    check("gives the second language a service of its own", ok and languages.current(code="tr")[1] is own and models.current()[1] is m, why)
    there, here = dictate(wav, 11, "--profile", store.profile("tr"))[1], dictate(wav, 11)[1]
    check("sends only that language there", there.startswith("Hello from the test server") and right(here, SAID) >= .95, f"{there[:40]} / {here[:40]}")
    with mock.patch.object(store, "language", return_value="tr"):
        words_there = store.engine_words()
    check("reads a sound with it too", models.transcribe(wav, words_there).startswith("Hello from the test server"))
    store.set_pref("languages", {"pair": ["en"], "now": "en"})
    models._apply([(f"profiles.{store.profile('tr')}", None)], False)

    # a model that cannot start
    before = conf.read_text()
    ok, why = models._apply([("engine", "cohere"), ("cohere.model", "missing.gguf")], False)
    check("goes back when a model does not start", not ok and conf.read_text() == before and store.state() == "idle", why)

    # the models on another disk. The folder so far is a link to the person's own models, so this uses a new one:
    # there the model has a second name, and taking that away again never touches the file itself
    import place
    link, own_file = home / ".local/share/voxtype/models", m.file.resolve()
    side = Path(tempfile.mkdtemp(prefix=".wordkeep-engine-", dir=own_file.parent.parent))
    try:
        link.unlink()
        link.mkdir()
        try:
            (side / "first").mkdir()
            os.link(own_file, side / "first" / m.file.name)
            link.rmdir()
            link.symlink_to(side / "first")
            models._apply([("engine", m.engine), (f"{m.engine}.model", m.name), ("whisper.mode", "local")], False)
            done = []
            with mock.patch.object(models, "background", lambda work, then: then(*work())):
                models.catch_up(lambda *a: done.append(a))
            ok = done[0][0] and store.config()["vad"]["model"] == str(models.DETECTOR)
            history = home / ".local/share/voxtype/history"
            before = sum(f.read_text().count('"no_speech"') for f in history.glob("*.jsonl"))
            short = [dictate(None, s)[:2] for s in (.3, .3, .8, 1.5)]
            heard = sum(f.read_text().count('"no_speech"') for f in history.glob("*.jsonl")) - before
            import keep
            time.sleep(1)
            check("keeps no sound of silence", not list(keep.FOLDER.glob("*.flac")))
            text = dictate(wav, 11)[1]
            t = time.monotonic()
            while not (sound := store.recording(store.dictations()[0])) and time.monotonic() - t < 8:
                time.sleep(.1)
            again = models.write_again(store.dictations()[0], m, False) if sound else ""
            check("keeps the sound, and another model can write it", right(text, SAID) > .9 and right(again, SAID) > .94, f"{right(again, SAID):.0%} right, {sound.stat().st_size // 1024 if sound else 0} KB")
            check("writes nothing when nobody spoke", ok and short == [("recording", "")] * 4 and heard == 4, f"{heard} of 4 recordings had no speech")
            (side / "second").mkdir()
            t = time.monotonic()
            ok, why = place.move(side / "second", lambda _part: None)
            text = dictate(wav, 11)[1]
            check("moves the models and still hears the words", ok and place.now()[0] == side / "second" / place.NAME / "speech" and right(text, SAID) > .9
                  and not (side / "first").exists(), why or f"{time.monotonic() - t:.1f} s with a dictation")
        except OSError as e:
            check("moves the models and still hears the words", False, str(e))
    finally:
        shutil.rmtree(side)
    check("leaves the person's own models alone", own_file.exists() and own_file.stat().st_size == m.size)


if __name__ == "__main__":
    sys.exit(main())
