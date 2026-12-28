"""Which model turns the voice into text, and which one tidies it: what there is, what fits, how to switch.

A switch is made on a copy of the settings. An online service is tried with a short sound first, the
way a real dictation would reach it, and the real settings change only when that worked.
"""
import glob
import hashlib
import ipaddress
import json
import os
import re
import shlex
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path

from gi.repository import GLib

import sounds
import store
from words import tr

MODELS = Path(store.HISTORY).parent / "models"
KEYS = store.CONFIG.parent / "keys"
OLLAMA = "http://127.0.0.1:11434"


moving = False  # the models are on their way to another disk


class Local:
    def __init__(self, engine, name, title, about, size, logo, speaks):
        self.engine, self.name, self.title, self.about, self.size = engine, name, title, about, size
        self.logo, self.speaks = logo, frozenset(speaks.split())
        self.file = MODELS / (f"ggml-{name}.bin" if engine == "whisper" else name)
        self.part = self.file.with_name(f".{self.file.name}.part")

    @property
    def installed(self):
        return self.file.exists()


# What each model file says about itself. Whisper knows 99; these are the ones the app has names for.
COHERE = "en fr de it es pt el nl pl zh ja ko vi ar"
QWEN = "zh en ar de fr es pt id it ko ru th vi ja tr hi ms nl sv da fi pl cs fa el ro hu mk"
PARAKEET = "en de fr es it pt ru uk hr sl lv lt et fi sv da nl pl cs sk hu ro bg el"
WHISPER = " ".join(sorted({*COHERE.split(), *QWEN.split(), *PARAKEET.split()}))

# Sizes are what Voxtype 1.4.3 downloads.
LOCAL = [
    Local("cohere", "cohere-transcribe-2.0-Q8_0.gguf", "Cohere 2.0", "Best with accents and names", 2352361856, "cohere", COHERE),
    Local("cohere", "cohere-transcribe-2.0-nano-Q8_0.gguf", "Cohere 2.0 Nano", "Small and quick", 527797280, "cohere", COHERE),
    Local("parakeet", "parakeet-ultra-Q8_0.gguf", "Parakeet Ultra", "Very fast", 740363168, "nvidia", PARAKEET),
    Local("gguf", "Qwen3-ASR-1.7B-Q8_0.gguf", "Qwen3-ASR", "Good with many languages", 2185030624, "qwen", QWEN),
    Local("gguf", "Qwen3-ASR-0.6B-Q8_0.gguf", "Qwen3-ASR Small", "Many languages, for smaller graphics cards", 850423456, "qwen", QWEN),
    Local("whisper", "large-v3-turbo", "Whisper Turbo", "Knows the most languages. Can repeat itself in long dictations", 1624555275, "openai", WHISPER),
    Local("whisper", "small", "Whisper Small", "Many languages, for older computers", 487601967, "openai", WHISPER),
    Local("whisper", "small.en", "Whisper Small English", "For older computers", 487614201, "openai", "en"),
    Local("whisper", "base.en", "Whisper Base English", "For very old computers", 147964211, "openai", "en"),
]


class Online:
    """extra: settings that keep the promises here. No live streaming, because it skips the clean-up, and no rewording by the service."""
    def __init__(self, id, title, model="", about="", preset=False, extra=(), api=None):
        self.id, self.title, self.model, self.about, self.preset, self.extra, self.api = id, title, model, about, preset, extra, api


ONLINE = [
    Online("groq", "Groq", "whisper-large-v3-turbo", "Whisper, very fast", True, api="https://api.groq.com/openai/v1"),
    Online("openai", "OpenAI", "gpt-transcribe", "GPT Transcribe", True, api="https://api.openai.com/v1"),
    Online("mistral", "Mistral", "voxtral-mini-transcribe-3", "Voxtral", True, api="https://api.mistral.ai/v1"),
    Online("together", "Together AI", "openai/whisper-large-v3", "Whisper", True, api="https://api.together.ai/v1"),
    Online("deepgram", "Deepgram", "nova-3", "Nova", extra=(("deepgram.streaming", "false"),)),
    Online("elevenlabs", "ElevenLabs", "", "Scribe", extra=(("elevenlabs.mode", "batch"),)),
    Online("assemblyai", "AssemblyAI", None, "Dictation", extra=(("assemblyai.cleanup", "false"),)),
    Online("soniox", "Soniox", "", "60 languages", extra=(("soniox.streaming", "false"),)),
    Online("xai", "xAI", None, "Grok speech to text"),
    Online("custom", "Your own server", "", "OpenAI format"),
]


def begun(m):
    """How much of it a stopped download left behind. The next one goes on from there."""
    try:
        return 0 if m.installed or m.name in Download.active else m.part.stat().st_size
    except OSError:
        return 0


def size(n):
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.0f} MB"


# ---- this computer

def cards():
    """[(name, 'card' or 'built in', bytes)] from Vulkan, whoever made the card and whichever driver runs it. Empty when that does not work."""
    try:
        r = subprocess.run([sys.executable, "-I", str(Path(__file__).with_name("gpu.py"))], capture_output=True, text=True, timeout=10)
        return [(short_name(name), kind, size) for name, kind, size in json.loads(r.stdout) if kind]
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []


def short_name(gpu):
    """'NVIDIA GeForce RTX 3060 Laptop GPU (NVK GA106)' is an 'RTX 3060 Laptop GPU'. The end in brackets is the driver's."""
    gpu = re.sub(r"\((?:R|TM)\)", "", gpu, flags=re.I)
    return re.sub(r"\s*\(.*\)$", "", gpu).strip().removeprefix("NVIDIA ").removeprefix("AMD ").removeprefix("GeForce ")


_pc = None  # what computer() found last


def computer():
    """{'gpu': name or None, 'vram': bytes, 'ram': bytes, 'cores': n}. Graphics built into the processor have no memory of their own, so they are no card."""
    global _pc
    gpu, vram = None, 0
    if shutil.which("nvidia-smi"):
        try:
            r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                               capture_output=True, text=True, timeout=5)
            for line in r.stdout.splitlines():
                name, _, mb = line.rpartition(",")
                if mb.strip().isdigit() and int(mb) * 2**20 > vram:
                    gpu, vram = short_name(name.strip()), int(mb) * 2**20
        except (OSError, subprocess.TimeoutExpired):
            pass
    seen = [] if gpu else cards()  # NVIDIA's own tool is missing with the free driver, and does not know other cards
    gpu, vram = max(((name, size) for name, kind, size in seen if kind == "card"), key=lambda c: c[1], default=(gpu, vram))
    if not gpu and not seen:
        for f in glob.glob("/sys/class/drm/card*/device/mem_info_vram_total"):
            try:
                n = int(Path(f).read_text())
            except (OSError, ValueError):
                continue
            if n > vram:
                gpu, vram = "AMD graphics", n
    ram = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    _pc = {"gpu": gpu, "vram": vram, "ram": ram, "cores": os.cpu_count() or 1}
    return _pc


def card_name(gpu):
    """The name in three lines that fit between the fans: ('RTX', '4090', 'Laptop'). Whole words, the number large."""
    extra = {"gpu", "graphics", "generation", "edition", "workstation", "server", "with", "design", "nvidia", "geforce", "amd", "intel", "(tm)", "(r)"}
    words = [w for w in gpu.split() if w.lower() not in extra] or gpu.split()
    at = next((i for i, w in enumerate(words) if any(c.isdigit() for c in w)), 0)

    def fit(some, most=9):
        line = ""
        for w in some:
            if len(f"{line} {w}".strip()) > most:
                break
            line = f"{line} {w}".strip()
        return line
    number = words[at] if len(words[at]) <= 8 else words[at].split("-")[0][:8]
    return fit(words[:at]), number, fit(words[at + 1:])


def memory(pc):
    """The graphics memory now: {'speech', 'tidy', 'used', 'total'} in bytes, or None when it cannot be read."""
    if not pc["vram"]:
        return None
    now = {"speech": 0, "tidy": 0, "used": 0, "total": pc["vram"]}
    ok, out, _err = _run(["nvidia-smi", "--query-compute-apps=used_memory,process_name", "--format=csv,noheader,nounits"], timeout=5)
    # Ollama and its engine may be busy for another program: they count only when they tidy for us.
    kind = tidy()["kind"]

    def ours(name):
        return kind == "own" and "wordkeep-models" in name or kind == "ollama" and "ollama" in name
    if not ok:
        if not re.search("AMD|Radeon", pc.get("gpu") or ""):
            return None  # what there is to read would be about the graphics in the processor
        try:
            now["used"] = max(int(Path(f).read_text()) for f in glob.glob("/sys/class/drm/card*/device/mem_info_vram_used"))
        except (OSError, ValueError):
            return None
        return now
    for line in out.splitlines():
        mb, _, name = line.partition(",")
        if mb.strip().isdigit():
            part = "speech" if "voxtype" in name else "tidy" if ours(name.strip()) else None
            if part:
                now[part] += int(mb) * 2**20
    ok, out, _err = _run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], timeout=5)
    used = [int(x) for x in out.split() if x.isdigit()]
    now["used"] = max(used, default=0) * 2**20
    return now


def has(pc, gb):
    """Is this a card sold with that much memory? Cards report a little less: 6141 MiB on one of 6 GB."""
    return pc["vram"] >= gb * .95 * 2**30


def suggested(pc):
    """The name of the model to start with."""
    if has(pc, 6):
        return "cohere-transcribe-2.0-Q8_0.gguf"
    if has(pc, 2) or (pc["cores"] >= 8 and pc["ram"] >= 7 * 10**9):
        return "cohere-transcribe-2.0-nano-Q8_0.gguf"
    return "small.en" if pc["cores"] >= 4 else "base.en"


# ---- when the speech model leaves the memory

RELEASE = "inference.gpu_release"
OURS = 'gpu_release = "idle"  # wordkeep'  # five minutes after the last dictation


def rest(engine):
    """The settings with which a speech model does not stay in the memory for good.
    Voxtype can keep Cohere on a graphics card for five more minutes, so the next dictation starts at once. Everything else
    leaves after each dictation and loads again while the person talks: Whisper and Qwen never leave otherwise (Voxtype 1.4.3)."""
    if engine == "cohere" and _can_release() and has(_pc or computer(), 4):
        return [("cohere.on_demand_loading", "false"), (RELEASE, "idle")]
    return [(f"{engine}.on_demand_loading", "true")]


def _can_release():
    """Whether our line fits into the settings as they are: the person may have said something else, or written the section in another way."""
    try:
        text = store.CONFIG.read_text(encoding="utf-8") if store.CONFIG.exists() else ""
        return tomllib.loads(released(text, True))["inference"]["gpu_release"] == "idle"
    except (OSError, ValueError, KeyError, TypeError):
        return False


def released(text, on):
    """The settings with or without our line. `voxtype config set` does not know this one yet. A line of the person's own stays."""
    text = re.sub(rf"^[ \t]*{re.escape(OURS)}[ \t]*\n", "", text.rstrip("\n") + "\n", flags=re.M)
    if not on or "gpu_release" in tomllib.loads(text).get("inference", {}):
        return text
    if re.search(r"^\s*\[\s*inference\s*\]", text, re.M):
        return re.sub(r"^\s*\[\s*inference\s*\].*$", lambda m: f"{m[0]}\n{OURS}", text, count=1, flags=re.M)
    return f"{text.rstrip()}\n\n[inference]\n{OURS}\n"


# ---- what is in use

def current(c=None):
    """('local', Local) or ('online', Online) or ('other', name)"""
    c = c if c is not None else store.config()
    engine = c.get("engine", "whisper")
    part = c.get(engine, {})
    if engine == "whisper" and part.get("mode") == "remote":
        id = part.get("remote_provider") or "custom"
        return next((("online", o) for o in ONLINE if o.id == id), ("other", id))
    for o in ONLINE:
        if o.id == engine and not o.preset:
            return "online", o
    name = part.get("model", "")
    return next((("local", m) for m in LOCAL if m.engine == engine and m.name == name), ("other", name or engine))


def where():
    """Where the running engine works: 'graphics card', 'processor' or None when it is not running."""
    try:
        state = json.loads((store.RUN / "accel.json").read_text())["state"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return "graphics card" if state == "gpu" else "processor"


# ---- switching

def _run(args, text=None, timeout=60):
    try:
        r = subprocess.run(args, input=text, capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        return False, "", tr("It took too long")
    except OSError as e:
        return False, "", str(e)


def _reason(text):
    """The useful line of an engine error, in words a person can use."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)
    low = text.lower()
    if re.search(r"\b401\b|\b403\b|invalid.{0,12}key|authentication failed|rejected the api key", low):
        return tr("The key was not accepted")
    if re.search(r"\b402\b|quota|insufficient|billing", low):
        return tr("The key works, but there is no credit left")
    if "429" in low:
        return tr("Too many requests. Try again in a minute")
    if "missing or incomplete" in low:
        return tr("The model is not complete. Download it again")
    if re.search(r"\b404\b|model.{0,30}not (found|exist)", low):
        return tr("That model or address was not found")
    if re.search(r"resolve|connect|network|timed? ?out|took too long|dns", low):
        return tr("It could not be reached")
    lines = [x.strip() for x in text.splitlines() if "error" in x.lower()] or text.strip().splitlines() or [tr("It did not work")]
    return lines[-1][:140]


def transcribe(sound, engine, patience=60):
    """What the speech model writes for a sound file. engine: store.engine_words() of the language it is in."""
    engine = list(engine)
    with tempfile.TemporaryDirectory(prefix="wordkeep-") as folder:
        if engine and engine[0].startswith("@"):
            # One copy of the settings is looked at and then used, so a change meanwhile cannot send the sound somewhere else.
            where, copy, text = engine.pop(0), Path(folder) / "config.toml", store.CONFIG.read_text(encoding="utf-8")
            c, changes = tomllib.loads(text), []
            if store.destination(where[1:].split()[0], c) != where:
                raise RuntimeError(tr("The settings changed meanwhile. Please try again"))
            if engine[:1] == ["--profile"]:  # a service for the second language: the command knows no profiles
                changes, engine = profile_as_plain(c["profiles"][engine[1]]), []
            why = _write_changed(copy, text, changes)
            if why:
                raise RuntimeError(why)
            engine = ["-c", str(copy), *engine]
        ok, out, err = _run([store.VOXTYPE, "-q", *engine, "transcribe", str(sound)], timeout=patience)
    if not ok:
        raise RuntimeError(_reason(err) if err.strip() else tr("The speech model did not answer"))
    # The command says what it does first; the text follows after an empty line.
    return re.split(r"\n\s*\n", out.strip())[-1].strip()


def profile_as_plain(p):
    """The settings that make the plain setup do what a profile with an online service does."""
    engine, model, code = p["engine"], p.get("model"), p.get("language")
    if engine == "remote":
        return [("whisper.mode", "remote"), ("engine", "whisper"), *([("whisper.remote_model", model)] if model else []), *([("whisper.language", code)] if code else [])]
    return [("engine", engine), *([(f"{engine}.model", model)] if model else []), *([(SPOKEN[engine], code)] if code and engine in SPOKEN else [])]


def write_again(d, m, tidied):
    """What another model on this computer makes of a kept recording. Nothing leaves the computer here, so an online service does not tidy it."""
    sound, code = store.recording(d), d.language or store.language()
    if not sound:
        raise RuntimeError(tr("The recording is not there any more"))
    words = [*(["--whisper-mode", "local"] if m.engine == "whisper" else []), "--engine", m.engine, "--model", m.name, *([] if m.engine == "parakeet" else ["--language", code])]
    with tempfile.TemporaryDirectory(prefix="wordkeep-", dir=store.RUN if store.RUN.is_dir() else None) as folder:
        plain = Path(folder) / "again.wav"
        try:
            sounds.to_wav(sound, plain)
        except OSError:
            raise RuntimeError(tr("The recording could not be read")) from None
        text = transcribe(plain, words, 300)
    if text and tidied and tidy()["kind"] != "online":
        ok, better, _err = _run([os.path.expanduser(store.CLEANUP), "--here", *([] if code == "en" else ["--language", code])], text)
        text = better.strip() if ok and better.strip() else text  # never less than what was heard
    return text


def background(work, done):
    def go():
        try:
            ok, message = work()
        except Exception as e:  # the person must see a failure, whatever it was
            ok, message = False, str(e)[:140]
        GLib.idle_add(lambda: done(ok, message) and False)
    threading.Thread(target=go, daemon=True).start()


_one = threading.RLock()  # one change of the settings at a time


def change(settings, done):
    """Ordinary settings, {name: value}. done(True) means the engine runs with them."""
    text = {k: str(v).lower() if isinstance(v, bool) else None if v is None else str(v) for k, v in settings.items()}
    background(lambda: _apply(list(text.items()), False), done)


def use_microphone(name, done):
    def work():
        with _one:
            before = store.UNIT.read_text(encoding="utf-8") if store.UNIT.exists() else None
            if store.set_microphone(name) and _run(["systemctl", "--user", "daemon-reload"])[0] and _restart():
                return True, ""
            if before is not None:
                store.write(store.UNIT, before)
            else:
                store.UNIT.unlink(missing_ok=True)
            _run(["systemctl", "--user", "daemon-reload"])
            _restart()
            return False, tr("The microphone could not be changed")
    background(work, done)


# Silero, 0.9 MB, comes with the app: it hears whether anybody spoke. Without it the speech models write "Okay" for silence.
DETECTOR = Path(__file__).resolve().with_name("silero-vad.bin")


# Runs beside every recording and must not hold it up, so the shell does not wait for it.
KEEPER = f"python3 {shlex.quote(str(Path(__file__).resolve().with_name('keep.py')))} & # wordkeep"


def _keeper(c):
    """'ours', 'old' when the app was somewhere else before, 'other' for a command of the person, or None."""
    now = c.get("output", {}).get("pre_recording_command")
    if not now:
        return None
    return "ours" if now == KEEPER else "old" if now.endswith("& # wordkeep") else "other"


def catch_up(done):
    """For settings from before Wordkeep noticed silence and kept recordings, and when the app has moved. What somebody chose stays."""
    def work():
        with _one:
            if not _idle() or store.state() in ("off", "stopped"):
                return True, ""  # a dictation that is switched off is not switched on for this
            c, changes = store.config(), []
            vad = c.get("vad")
            model = Path((vad or {}).get("model") or "")
            if vad is None:
                changes += [("vad.enabled", "true"), ("vad.backend", "whisper"), ("vad.model", str(DETECTOR))]
                if "on_no_speech" not in c.get("output", {}).get("notification", {}):
                    changes.append(("output.notification.on_no_speech", "false"))
            elif model.name == DETECTOR.name and not model.exists():
                changes.append(("vad.model", str(DETECTOR)))
            if _keeper(c) == "old" or _keeper(c) is None and store.prefs().get("recordings", True):
                changes.append(("output.pre_recording_command", KEEPER))
            if store.rests() and "cohere" in (store.prefs().get("rested") or {}) and c.get("cohere", {}).get("on_demand_loading") is True:
                better = rest("cohere")
                changes += better if len(better) > 1 else []
            return _applied(changes, False) if c and changes else (True, "")
    background(work, done)


def keeps_recordings(c):
    return _keeper(c) in ("ours", "old") and store.prefs().get("recordings", True)


def keep_recordings(on, done):
    """Off also deletes the ones there are."""
    def work():
        with _one:
            if not on:
                store.set_pref("recordings", False)
                store.drop_recordings()
                return True, ""
            kind = _keeper(store.config())
            if kind == "other":
                return False, tr("Your Voxtype settings already run another command when a recording starts")
            ok, why = (True, "") if kind == "ours" else _applied([("output.pre_recording_command", KEEPER)], False)
            if ok:
                store.set_pref("recordings", True)
            return ok, why
    background(work, done)


def put_back(settings):
    """The settings as they were, when a later step of the same change failed."""
    store.write(store.CONFIG, settings)
    return _restart()


def _apply(changes, test):
    with _one:
        return _applied(changes, test)


def _write_changed(file, before, changes):
    """Writes the settings with some changes to a file of ours. Returns why it did not work, or None."""
    file.touch(0o600)
    file.write_text(before, encoding="utf-8")
    for key, value in changes:
        if key == RELEASE:
            file.write_text(released(file.read_text(encoding="utf-8"), value is not None), encoding="utf-8")
            continue
        args = ["unset", key] if value is None else ["set", key, value]
        ok, _out, err = _run([store.VOXTYPE, "-c", str(file), "config", *args])
        if not ok and value is not None:
            return _reason(err)
        if value is None and _set(file, key):  # it also complains about removing what is not there, so look at the result
            return tr("A setting could not be removed, so nothing was changed")
    return None


def _applied(changes, test):
    """Makes the changes on a copy, tries it, then puts it in place and restarts. Goes back if the engine does not start.
    test: True tries them with a sound. A list is tried in their place, because `voxtype transcribe` knows no profiles."""
    if not _idle():
        return False, tr("Finish your dictation first")
    before = store.CONFIG.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="wordkeep-") as d:
        copy, trial = Path(d) / "config.toml", Path(d) / "trial.toml"
        for file, some in ((copy, changes), (trial, test if isinstance(test, list) else [])):
            why = _write_changed(file, before, some)
            if why:
                return False, why
        if test:
            sound = Path(d) / "try.wav"
            with wave.open(str(sound), "wb") as w:  # a quiet hum: enough for a real request, and nobody's voice
                w.setparams((1, 2, 16000, 0, "NONE", ""))
                w.writeframes(b"".join(struct.pack("<h", 300 if i // 40 % 2 else -300) for i in range(24000)))
            ok, _out, err = _run([store.VOXTYPE, "-c", str(trial if isinstance(test, list) else copy), "transcribe", str(sound)], timeout=45)
            if not ok:
                return False, _reason(err)
        after = copy.read_text(encoding="utf-8")
    if store.CONFIG.read_text(encoding="utf-8") != before:
        return False, tr("The settings changed meanwhile. Please try again")
    store.write(store.CONFIG, after)
    if _restart():
        return True, ""
    store.write(store.CONFIG, before)
    _restart()
    return False, tr("The engine did not start with it, so nothing was changed")


def _set(file, key):
    """Whether the settings hold this key."""
    at = tomllib.loads(file.read_text(encoding="utf-8"))
    for part in key.split("."):
        if not isinstance(at, dict) or part not in at:
            return False
        at = at[part]
    return True


def _restart():
    """Waits for a dictation in progress to end, restarts, and says whether the engine came up."""
    return _idle() and _run(["systemctl", "--user", "restart", store.SERVICE])[0] and _up(20)


def start_engine():
    """The first time, and from then on at every login. A large model takes a while from a slow disk."""
    ok, _out, err = _run(["systemctl", "--user", "enable", "--now", store.SERVICE])
    if not ok:
        return False, (err.strip().splitlines() or [""])[-1][:140] or tr("The engine did not start")
    return (True, "") if _up(90) else (False, tr("The engine did not start"))


def _idle():
    """Waits until nobody is talking. The longest dictation is an hour."""
    for _ in range(4000):
        if store.state() in ("idle", "off", "stopped"):
            return True
        time.sleep(1)
    return False


def _up(seconds):
    ready = 0
    for _ in range(seconds * 4):
        time.sleep(.25)
        up = _run(["systemctl", "--user", "is-active", store.SERVICE])[1].strip() == "active"
        ready = ready + 1 if up and store.state() == "idle" else 0
        if ready >= 4:  # still there a second later: it did not fall over while loading
            return True
    return False


SPOKEN = {"deepgram": "deepgram.language", "elevenlabs": "elevenlabs.language_code", "assemblyai": "assemblyai.language_codes", "xai": "xai.language"}  # Soniox hears it by itself


def shared(o):
    """Those that Voxtype keeps in one place, so only one of them can be in use at a time."""
    return o.preset or o.id == "custom"


def _server_settings(o, address, key):
    """The key file is named only for the person's own server: Voxtype would send a named one to every service."""
    return [("whisper.remote_endpoint", address if o.id == "custom" else None), ("whisper.remote_provider", o.id if o.preset else None),
            ("whisper.remote_api_key_file", str(key) if key and o.id == "custom" else None)]


def online_changes(o, model="", address="", key=None, code=None):
    """For the first language, code. The service is told which one it is: some take everything for English otherwise."""
    if shared(o):
        return [*_server_settings(o, address, key), ("whisper.remote_model", model or None), *([("whisper.language", code)] if code else []),
                ("whisper.mode", "remote"), ("engine", "whisper")]
    return [("engine", o.id), *o.extra, *([(f"{o.id}.model", model)] if model else []), *([(SPOKEN[o.id], code)] if code and o.id in SPOKEN else [])]


def second_changes(o, model, address, key, code, first, command):
    """For the second language, which is a profile. first: the service of the first one, or None. command: its clean-up, or None."""
    p = f"profiles.{store.profile(code)}"
    base = [*_server_settings(o, address, key), *([] if first is o else [("whisper.remote_model", None)])] if shared(o) else list(o.extra)
    return [*base, (p, None), (f"{p}.engine", "remote" if shared(o) else o.id), *([(f"{p}.model", model)] if model else []), (f"{p}.language", code),
            *([(f"{p}.post_process_command", command)] if command else [])]


def safe_address(address):
    """https anywhere, plain http only inside this computer or the home network: the key and the voice travel there."""
    try:
        u = urllib.parse.urlsplit(address)
        host = u.hostname or ""
    except ValueError:
        return False
    if u.username or u.password or u.query or u.fragment:
        return False  # the address stands in the settings, where a key must never be
    if u.scheme == "https":
        return bool(host)
    if u.scheme != "http":
        return False
    try:
        return host == "localhost" or ipaddress.ip_address(host).is_private
    except ValueError:
        return False


def server(address):
    try:
        u = urllib.parse.urlsplit(address)
        return u.scheme, u.hostname, u.port
    except ValueError:
        return None


def own_key(address):
    """The key file of the person's own server at this address. Every server has another one, so none can get the key of another."""
    return KEYS / f"custom-{hashlib.sha256(repr(server(address)).encode()).hexdigest()[:12]}"


def _own_keys():
    return [*KEYS.glob("custom-*"), *KEYS.glob("custom")]


def use_online(o, key, model, address, done, changes=None):
    """Saves the key if one was typed, tries the service, and switches. A new key that fails is not kept.
    changes(key file or None): (what to change, what to try). Asked when nothing else is being changed."""
    changes = changes or (lambda saved: (online_changes(o, model, address, saved, store.pair()[0]), True))
    if o.id == "custom" and not safe_address(address):
        done(False, tr("The address must start with https://, or be a computer in your own network"))
        return
    own = o.id == "custom"
    file = own_key(address) if own else KEYS / o.id

    def save(text):
        """The engine keeps the keys of the services it knows. It has room for one server only, so those are ours."""
        if own:
            KEYS.mkdir(parents=True, exist_ok=True, mode=0o700)
            store.write(file, text) if text else file.unlink(missing_ok=True)
            return True, ""
        ok, _out, err = _run([store.VOXTYPE, "keys", "set", o.id], text) if text else _run([store.VOXTYPE, "keys", "remove", o.id])
        return ok, "" if ok else _reason(err)

    def work():
        with _one:
            old = file.read_text() if file.exists() else None
            try:
                plan = changes(file if key or old is not None else None)
            except ValueError as e:
                return False, str(e)
            if key:
                ok, message = save(key)
                if not ok:
                    return ok, message
            try:
                ok, message = _apply(*plan)
            except Exception as e:
                ok, message = False, str(e)[:140]
            if not ok and key:
                save(old)
            if ok and own:
                for other in _own_keys():
                    if other != file:
                        other.unlink()  # of a server that is not used any more
            return ok, message.replace(key, "…") if key else message
    background(work, done)


def has_key(o):
    return bool(_own_keys()) if o.id == "custom" else (KEYS / o.id).exists()


def forget_key(o, done):
    def work():
        if o.id == "custom":
            for f in _own_keys():
                f.unlink()
            return True, ""
        ok, _out, err = _run([store.VOXTYPE, "keys", "remove", o.id])
        return ok, "" if ok else _reason(err)
    background(work, done)


# ---- downloads

class Download:
    """One model on its way. Goes on while the window is open; the engine picks an interrupted one up again."""
    active = {}

    def __init__(self, m, done):
        self.m, self.done, self.part, self.stopped, self.listeners = m, done, 0.0, False, []
        self.after = []  # others who want to know how it ended
        Download.active[m.name] = self
        self.proc = subprocess.Popen([store.VOXTYPE, "setup", "--download", "--model", m.name, "--progress-format", "json"],
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True)
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        message = ""
        for line in self.proc.stdout:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if e.get("event") == "progress" and e.get("total"):
                part = e["bytes"] / e["total"]
                if part - self.part > .004 or part >= 1:
                    self.part = part
                    GLib.idle_add(self.tell)
            elif e.get("event") == "error":
                message = _reason(str(e.get("message") or e.get("error") or ""))
        ok = self.proc.wait() == 0

        def end():
            Download.active.pop(self.m.name, None)
            for tell in (self.done, *self.after):
                tell(ok, "" if self.stopped else message or tr("The download stopped"))
        GLib.idle_add(lambda: end() and False)

    def tell(self):
        for f in list(self.listeners):
            f(self.part)
        return False

    def stop(self):
        self.stopped = True
        try:
            os.killpg(self.proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass


def remove(m):
    if moving or current()[1] is m:
        return False
    for f in (m.file, m.part):
        f.unlink(missing_ok=True)
    return True


# ---- the clean-up model

def tidy():
    """{'kind': 'rules'|'own'|'ollama'|'online', 'model': …, 'service': …}"""
    return store.prefs().get("cleanup") or {"kind": "rules"}


def judges(code=None):
    """Whether the clean-up in use can tell a name from an everyday word in a language, usually the one that is on."""
    t, code = tidy(), code or store.language()
    return t["kind"] != "rules" and code in t.get("judges", [code])


def ollama_models():
    """Those on this computer. Ollama also lists models that run at its own company."""
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(OLLAMA + "/api/tags", timeout=2) as r:
            found = json.load(r)["models"]
    except (OSError, ValueError, KeyError):
        return []
    return sorted(((m["name"], m.get("size", 0)) for m in found if not (m.get("remote_host") or m["name"].endswith("cloud")) and "completion" in m.get("capabilities", ["completion"])), key=lambda x: x[1])


def let_go(before):
    """Takes the Ollama model used until now out of the memory. The clean-up asks Ollama to keep it there for good."""
    now = tidy()
    if before["kind"] != "ollama" or (now["kind"], now.get("model")) == ("ollama", before["model"]):
        return
    req = urllib.request.Request(OLLAMA + "/api/generate", json.dumps({"model": before["model"], "keep_alive": 0}).encode(), {"Content-Type": "application/json"})
    try:
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=10).close()
    except OSError:
        pass  # it is not running, so it holds nothing


def ollama_rests(name):
    """The model was asked to stay for good. If it is in the memory now, it goes after ten minutes without work. False when it was not let go."""
    local = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with local.open(OLLAMA + "/api/ps", timeout=5) as r:
            if name not in [m["name"] for m in json.load(r)["models"]]:
                return True
    except (OSError, ValueError, KeyError) as e:
        return isinstance(getattr(e, "reason", e), ConnectionRefusedError)  # it is not running, so it holds nothing
    try:
        local.open(urllib.request.Request(OLLAMA + "/api/generate", json.dumps({"model": name, "keep_alive": "10m", "options": {"num_ctx": 4096}}).encode(), {"Content-Type": "application/json"}), timeout=20).close()
        return True
    except OSError:
        return False


class Stay(urllib.request.HTTPRedirectHandler):
    """A service that sends us elsewhere is not followed: the key would go along."""
    def redirect_request(self, *_):
        return None


def use_tidy_online(o, key, model, choose, done):
    """Asks the service one tiny question before choosing it, with the same request the clean-up makes."""
    def work():
        secret = key or (KEYS / o.id).read_text().strip()
        body = {"model": model, "messages": [{"role": "user", "content": "Reply with: ok"}]}
        req = urllib.request.Request(o.api + "/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json", "Authorization": f"Bearer {secret}", "User-Agent": "Wordkeep"})
        try:
            with urllib.request.build_opener(Stay).open(req, timeout=30) as r:
                json.load(r)["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            return False, _reason(f"{e.code} {e.read(2000).decode(errors='replace')}").replace(secret, "…")
        except (OSError, ValueError, KeyError, IndexError):
            return False, tr("It could not be reached")
        if key:
            ok, _out, err = _run([store.VOXTYPE, "keys", "set", o.id], key)
            if not ok:
                return False, _reason(err)
        return choose({"kind": "online", "service": o.id, "url": o.api, "model": model})
    background(work, done)
