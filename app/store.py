"""What the app reads and changes: dictations, names, settings. No interface code here."""
import datetime as dt
import functools
import difflib
import fcntl
import gzip
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import tempfile
import threading
import tomllib
import unicodedata
import zlib
from pathlib import Path
from urllib.parse import urlencode

from gi.repository import Gio, GLib

import keep

VERSION = "0.1.0-beta.1"
HOMEPAGE = "https://github.com/yigitcanozdemir/wordkeep"
HOME = Path.home()
PACKAGE = Path("/usr/lib/wordkeep")
UNITS = [HOME / ".config/systemd/user", Path("/etc/systemd/user"), Path("/usr/lib/systemd/user")]


def packaged(package, units):
    """True when the engine from our own package is the one to use. A Voxtype the person set up before stays in charge,
    because two of them would fight over the same settings and microphone."""
    return (package / "engine/voxtype").exists() and not any((u / "voxtype.service").exists() for u in units)


OURS = packaged(PACKAGE, UNITS)
SERVICE = "wordkeep-engine" if OURS else "voxtype"
VOXTYPE = str(PACKAGE / "engine/voxtype") if OURS else shutil.which("voxtype") or str(HOME / ".local/bin/voxtype")
HISTORY = HOME / ".local/share/voxtype/history"
CONFIG = HOME / ".config/voxtype/config.toml"
TERMS = HOME / ".config/voxtype/terms.txt"
INSTALLED = Path(__file__).resolve().is_relative_to(PACKAGE)  # also beside a Voxtype of the person's own
SOURCE = Path("/etc/apt/sources.list.d/wordkeep.sources")
CLEANUP = str(PACKAGE / "cleanup/cleanup.py") if INSTALLED else "~/.config/voxtype/cleanup.py"
# The microphone is set here: in the person's own service, or beside the packaged one, which updates replace.
UNIT = HOME / ".config/systemd/user/wordkeep-engine.service.d/microphone.conf" if OURS else HOME / ".config/systemd/user/voxtype.service"
PREFS = HOME / ".config/voxtype/app.json"
RUN = Path(GLib.get_user_runtime_dir()) / "voxtype"
BRIDGE = str(PACKAGE / "engine/voxtype-audio-bridge") if OURS else shutil.which("voxtype-audio-bridge") or str(HOME / ".local/bin/voxtype-audio-bridge")
ONLINE = ("deepgram", "elevenlabs", "assemblyai", "soniox", "xai")  # Voxtype's engines that are services
OVERLAY = "wordkeep@wordkeep.local"
KEYS = "org.gnome.settings-daemon.plugins.media-keys"
KEY_DIR = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/"


def run(args, done=None):
    """Runs a command off the interface thread; done(ok, output) comes back on it."""
    def work():
        try:
            r = subprocess.run(args, capture_output=True, text=True, timeout=60)
            ok, out = r.returncode == 0, (r.stdout if r.returncode == 0 else r.stderr or r.stdout).strip()
        except (OSError, subprocess.TimeoutExpired) as e:
            ok, out = False, str(e)
        if done:
            GLib.idle_add(lambda: done(ok, out) and False)
    threading.Thread(target=work, daemon=True).start()


def write(path, text):
    """All or nothing. A new file is private, and one that was there keeps its permissions."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with open(fd, "w", encoding="utf-8") as f:
            f.write(text)
        if path.exists():
            os.chmod(tmp, path.stat().st_mode & 0o777)
        os.replace(tmp, path)
    except OSError:
        os.unlink(tmp)
        raise


def lower(text, code=None):
    if (code or language()) in ("tr", "az"):  # capital ı is I, and capital i is İ
        text = text.replace("I", "ı").replace("İ", "i")
    return text.lower()


def plain(word, code=None):
    """Without capitals and commas, but with the signs that belong to a letter, as in दिन."""
    return "".join(x for x in unicodedata.normalize("NFC", lower(word, code)) if x == "_" or x.isalnum() or unicodedata.category(x)[0] == "M")


def newer(policy):
    """The version the system would update us to, from what apt-cache policy prints. None when there is none."""
    said = dict(re.findall(r"^  (Installed|Candidate): (\S+)$", policy, re.M))
    there, offered = said.get("Installed"), said.get("Candidate")
    return offered.replace("~", "-") if there and offered and "(none)" not in (there, offered) and there != offered else None


def updates():
    """Does the system bring new versions? The early ones before the first stable release came without a source, and a person can switch it off."""
    try:
        return INSTALLED and not re.search(r"^Enabled:\s*no", SOURCE.read_text(encoding="utf-8"), re.M | re.I)
    except (OSError, UnicodeDecodeError):
        return False


def update(done):
    """Is a newer Wordkeep waiting? Only reads what the system already knows, so nothing goes online. done(version or None), or nothing when it could not be read."""
    if not updates():
        done(None)
        return
    run(["env", "LC_ALL=C", "apt-cache", "policy", "wordkeep"], lambda ok, out: done(newer(out)) if ok else None)


def open_updates(failed):
    """The system's own updates window. failed() when there is none we know, or it did not work."""
    args = next((a for a in (["update-manager"], ["gnome-software", "--mode=updates"]) if shutil.which(a[0])), None)

    def work():
        try:  # it may stay open for as long as the person likes
            ok = args and subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
        except OSError:
            ok = False
        if not ok:
            GLib.idle_add(lambda: failed() and False)
    threading.Thread(target=work, daemon=True).start()


def watch(path, act):
    """Calls act() when path changes. Looks once a second when the system has no file watcher left."""
    try:
        m = Gio.File.new_for_path(str(path)).monitor(Gio.FileMonitorFlags.WATCH_MOVES, None)
        m.connect("changed", lambda *_: act())
        return m
    except GLib.Error:
        def seen():
            try:
                newest = [path.stat().st_mtime_ns] + ([f.stat().st_mtime_ns for f in path.iterdir()] if path.is_dir() else [])
            except OSError:
                return None
            return max(newest)
        last = [seen()]

        def look():
            now = seen()
            if now != last[0]:
                last[0] = now
                act()
            return True
        return GLib.timeout_add(1000, look)


# ---- dictations

class Dictation:
    def __init__(self, d):
        self.id = d["id"]
        self.raw = d.get("raw_text") or ""
        self.wrote = d.get("text") or ""
        self.text = d.get("corrected_text") if d.get("corrected_text") is not None else self.wrote
        self.start = dt.datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", d["ts_start"])).astimezone()
        self.day = self.start.date()
        self.seconds = (d.get("audio_ms") or 0) / 1000
        self.outcome = d.get("outcome")
        self.language = d.get("language")
        self.copied_only = bool((d.get("output") or {}).get("fell_back"))
        self.words = len(self.text.split())

    @functools.cached_property
    def fixed(self):
        """[(first word, last word + 1, what was heard)] for names it corrected, not commas or capitals."""
        a, b, code = self.raw.split(), self.text.split(), language()  # asked once: it reads a file
        out = []
        m = difflib.SequenceMatcher(None, [plain(w, code) for w in a], [plain(w, code) for w in b], autojunk=False)
        for op, i1, i2, j1, j2 in m.get_opcodes():
            if op == "replace":
                out.append((j1, j2, " ".join(a[i1:i2]).strip(" ,.")))
        return out


_days = {}  # {file: (its time and size, its dictations)}: only a day that changed is read again


def _day(file):
    s = file.stat()
    mark = (s.st_mtime_ns, s.st_size)
    if _days.get(file, (None,))[0] != mark:
        found = []
        with (gzip.open if file.suffix == ".gz" else open)(file, "rt", encoding="utf-8", errors="replace") as lines:
            for line in lines:
                try:
                    d = Dictation(json.loads(line))
                except (ValueError, KeyError):
                    continue
                if d.outcome != "cancelled" and not (d.outcome == "no_speech" and d.seconds < 2):  # the keys pressed by accident
                    found.append(d)
        _days[file] = mark, found
    return _days[file][1]


def dictations(packed=True):
    """All of them, the newest first. The engine packs days older than a week, and those take longer to read."""
    out, files = {}, [*(HISTORY.glob("*.jsonl.gz") if packed else ()), *HISTORY.glob("*.jsonl")]
    if packed:
        for gone in set(_days) - set(files):
            _days.pop(gone, None)
    for f in files:
        try:
            out.update((d.id, d) for d in _day(f))
        except (OSError, EOFError, zlib.error):
            continue  # it is being packed or deleted right now, or it is damaged
    return sorted(out.values(), key=lambda d: d.start, reverse=True)


def forget_kept():
    """Deletes what is kept beside the history: the recordings, those that failed, and text that could not be pasted."""
    drop_recordings()
    state = Path(os.environ.get("XDG_STATE_HOME") or HOME / ".local/state") / "voxtype"
    for f in [*state.glob("failed-audio/*.wav"), *state.glob("undelivered/*.txt")]:
        f.unlink(missing_ok=True)


def recording(d):
    """The sound of a dictation while it is kept, or None."""
    f = keep.FOLDER / f"{d.id}.flac"
    return f if f.exists() else None


def drop_recordings():
    """Also one that is being made: without its file it cannot be kept."""
    for f in [*keep.FOLDER.glob("*.flac"), *keep.FOLDER.glob(".*.part")]:
        f.unlink(missing_ok=True)


def correct(d, text, done):
    """Another text for a dictation; done(ok) comes back on the interface thread."""
    run([VOXTYPE, "history", "correct", d.id, "--", text], lambda ok, _out: done(ok))


def forget(d, done):
    """Deletes a dictation and its sound; done(ok) comes back on the interface thread."""
    def deleted(ok, _out):
        try:
            if ok:
                (keep.FOLDER / f"{d.id}.flac").unlink(missing_ok=True)
        except OSError:
            ok = False
        done(ok)
    run([VOXTYPE, "history", "delete", d.id], deleted)


def corrected(text, heard, name):
    """The text with the name where these words stand on their own."""
    return re.sub(rf"(?<!\w){re.escape(heard)}(?!\w)", lambda _m: name, text)


# ---- languages

def pair():
    """The languages at hand, one or two. The first is the engine's plain setup."""
    codes = (prefs().get("languages") or {}).get("pair")
    return codes if isinstance(codes, list) and codes and all(isinstance(c, str) for c in codes) else ["en"]


def rests():
    """Whether the models leave the memory when nobody dictates."""
    return prefs().get("free_memory") is True


def language():
    """The one that is on."""
    now = (prefs().get("languages") or {}).get("now")
    return now if now in pair() else pair()[0]


def profile(code):
    return f"wordkeep-{code}"


def talk(action):
    """The words after the program that start a dictation in the language that is on."""
    return ["record", action, *([] if language() == pair()[0] else ["--profile", profile(language())])]


def destination(code, c):
    """Where the sound of a language goes with these settings: "@en first here", or the service. A recording goes only where its person knew it would."""
    first = code == pair()[0]
    whisper, engine = c.get("whisper", {}), c.get("engine", "whisper") if first else c.get("profiles", {}).get(profile(code), {}).get("engine")
    place = f"@{code} {'first' if first else 'second'}"
    if engine == "remote" or first and engine == "whisper" and "remote" in (whisper.get("mode"), whisper.get("backend")):
        return f"{place} {whisper.get('remote_provider')} {whisper.get('remote_endpoint')}"
    return f"{place} {engine if engine in ONLINE else 'here'}"


def engine_words():
    """What models.transcribe() needs to use the model of the language that is on: first where it goes, then the words for Voxtype, which knows no profiles there."""
    where = destination(language(), config())
    p = config().get("profiles", {}).get(profile(language()), {}) if language() != pair()[0] else {}
    if p.get("engine") in ("remote", *ONLINE):
        return [where, "--profile", profile(language())]  # models.transcribe() knows what to do with it
    here = ["--whisper-mode", "local"] if p.get("engine") == "whisper" else []  # or it goes where the first language's Whisper is
    return [where, *here] + [w for key in ("engine", "model", "language") if p.get(key) for w in (f"--{key}", p[key])]


def set_languages(codes, now):
    """False when the talking shortcut could not follow. Then the language stays as it was too."""
    before = prefs().get("languages")
    set_pref("languages", {"pair": codes, "now": now})
    if _point_shortcut():
        return True
    set_pref("languages", before)
    return False


def swap():
    """The other language, unless a dictation is running: its text would get the wrong clean-up."""
    codes = pair()
    if len(codes) < 2 or state() not in ("idle", "off", "stopped"):
        return False
    return set_languages(codes, codes[1] if language() == codes[0] else codes[0])


# ---- names

def _name_line(line):
    """'Postgres: a database = post gress, post grass?' as (name, about, heard, the heard ones that must fit the sentence)."""
    left, _, right = line.partition("=")
    name, _, about = left.strip().partition(": ")
    heard = [h.strip() for h in right.split(",") if h.strip(" ?")]
    return name, about.strip(), [h.rstrip("? ") for h in heard], {h.rstrip("? ") for h in heard if h.endswith("?")}


def _heard_file(language):
    """Names are shared. How they are misheard belongs to one language."""
    return TERMS if language == "en" else TERMS.with_name(f"terms.{language}.txt")


def _heard_files():
    return [TERMS, *sorted(TERMS.parent.glob("terms.*.txt"))]


def _read_lines(file):
    try:
        lines = file.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [_name_line(line) for line in lines if line.strip() and not line.lstrip().startswith("#")]


def _name_lines(code=None):
    """The shared names with the ways they are misheard in a language, usually the one that is on."""
    lines, code = _read_lines(TERMS), code or language()
    if code == "en":
        return lines
    here = {name.lower(): (heard, fit) for name, _about, heard, fit in _read_lines(_heard_file(code))}
    return [(name, what, *here.get(name.lower(), ([], set()))) for name, what, _heard, _fit in lines]


def names(code=None):
    """{name: [heard, ...]} in the order of the file."""
    return {name: heard for name, _about, heard, _fit in _name_lines(code)}


def about(name, code=None):
    """(what the name is, the heard words that become it only where the sentence is about it)"""
    return next(((what, fit) for n, what, _heard, fit in _name_lines(code) if n.lower() == name.lower()), ("", set()))


def save_name(name, heard, old=None, what=None, fit=None, code=None):
    """Adds or changes one name; every other line of the file stays as it is. What is not given stays as it was."""
    clean = lambda t: " ".join(re.sub(r"[=,?]", " ", t).split())  # noqa: E731
    name = clean(name).replace(": ", " ")
    had = about(old or name, code)
    what, fit = clean(had[0] if what is None else what), had[1] if fit is None else fit
    heard = list(dict.fromkeys(h for h in heard if h and h.lower() != name.lower()))
    mine = _heard_file(code or language())
    for file in dict.fromkeys([TERMS, mine, *_heard_files()]):
        _save_line(file, old or name, name, what if file == TERMS else "", (heard, fit if what else set()) if file == mine else None)


def _save_line(file, old, name, what, forms):
    """One name in one file. Without `forms` the ways it is misheard there stay, and a file that lacks the name stays as it is."""
    lines = file.read_text(encoding="utf-8").splitlines() if file.exists() else []
    at = next((i for i, t in enumerate(lines) if not t.lstrip().startswith("#") and _name_line(t)[0].lower() == old.lower()), None)
    if at is None and forms is None and file != TERMS:
        return
    heard, fit = forms or (_name_line(lines[at])[2:] if at is not None else ([], set()))
    left = f"{name}: {what}" if what else name
    line = f"{left} = {', '.join(h + '?' if h in fit else h for h in heard)}" if heard else left
    if at is None:
        lines.append(line)
    else:
        lines[at] = line
    write(file, "\n".join(lines) + "\n")


def teach(name, heard, what=""):
    """Remembers one mishearing. With `what`, everyday words become the name only in a sentence about it."""
    known = {n.lower(): (n, h) for n, h in names().items()}
    clean = lower(" ".join("".join(x if x.isalnum() or x in "_'’-" or unicodedata.category(x)[0] == "M" else " " for x in heard).split()))
    first, already = known.get(name.strip().lower(), (name.strip(), []))
    had, fit = about(first)
    careful = bool(what.strip()) and everyday(clean)
    save_name(first, already + ([clean] if clean else []), what=what.strip() or had, fit=fit | {clean} if careful else fit - {clean})
    return first, clean


def refused():
    """{(what was written, the name)} the person said no to, in small letters."""
    return {tuple(r) for r in prefs().get("refused") or [] if isinstance(r, list) and len(r) == 2 and all(isinstance(x, str) for x in r)}


def refuse(heard, name):
    """Never asked again."""
    set_pref("refused", sorted(refused() | {(" ".join(heard.lower().split()), name.lower())}))


def accept(heard, name):
    """The person says it was this name. Unusual words are learned. Everyday ones only when they said before what the name is:
    otherwise they would change normal sentences too. Returns whether it was learned."""
    if everyday(heard) and not about(name)[0]:
        return False
    teach(name, heard, about(name)[0])
    return True


def remove_name(name):
    """Takes it off every list. Returns what stood there, for bring_back()."""
    gone = []
    for file in _heard_files():
        lines = file.read_text(encoding="utf-8").splitlines() if file.exists() else []
        mine = [t for t in lines if not t.lstrip().startswith("#") and _name_line(t)[0].lower() == name.lower()]
        if mine:
            write(file, "".join(t + "\n" for t in lines if t not in mine))
            gone.append((file, mine[0]))
    return gone


def bring_back(gone):
    for file, line in gone:
        lines = file.read_text(encoding="utf-8").splitlines() if file.exists() else []
        if not any(_name_line(t)[0].lower() == _name_line(line)[0].lower() for t in lines if not t.lstrip().startswith("#")):
            write(file, "\n".join([*lines, line]) + "\n")


_english = None


def everyday(text, code=None):
    """True when every word is ordinary English, so teaching it changes normal sentences too.
    There is no such list for other languages, or on a computer without one, so there anything may be."""
    code = code or language()
    if code != "en":
        return bool(plain(text, code))
    global _english
    if _english is None:
        try:
            with open("/usr/share/dict/words", encoding="utf-8") as f:
                _english = {w.strip() for w in f if w[:1].islower()}
        except OSError:
            _english = set()
    words = [plain(w, code) for w in text.split() if plain(w, code)]
    return bool(words) and (not _english or all(w in _english for w in words))


# ---- settings

def config():
    try:
        return tomllib.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def state():
    try:
        return (RUN / "state").read_text().strip() or "idle"
    except OSError:
        return "off"


def microphones():
    try:
        r = subprocess.run(["pactl", "-f", "json", "list", "sources"], capture_output=True, text=True, timeout=4)
        found = [(s["name"], s["description"]) for s in json.loads(r.stdout) if not s["name"].endswith(".monitor")]
    except (OSError, ValueError, subprocess.TimeoutExpired):
        found = []
    return [(n, "OBS output" if n == "Virtual-Mic-Source" else d) for n, d in found if "Loopback" not in d]


def microphone():
    try:
        m = re.search(r"^Environment=PIPEWIRE_NODE=(\S+)", UNIT.read_text(), re.M)
    except OSError:
        return None
    return m.group(1) if m else None


def set_microphone(name):
    """Writes it into the service, or takes it out with None. False when there is no service to write to."""
    if name is not None and not re.fullmatch(r"[\w.\-:]+", name):
        return False
    if name is None and not microphone():
        return True
    if OURS and not UNIT.exists():
        UNIT.parent.mkdir(parents=True, exist_ok=True)
        UNIT.write_text("[Service]\n")
    if not UNIT.exists():
        return False
    text, line = UNIT.read_text(), f"Environment=PIPEWIRE_NODE={name} PULSE_SOURCE={name}"
    if name is None:
        text = re.sub(r"^Environment=PIPEWIRE_NODE=.*\n?", "", text, flags=re.M)
    elif microphone():
        text = re.sub(r"^Environment=PIPEWIRE_NODE=.*$", line, text, flags=re.M)
    else:
        text = text.replace("[Service]\n", f"[Service]\n{line}\n", 1)
    write(UNIT, text)
    return True


TALK, SWAP = "voxtype record toggle", "swap.py"


def shortcut_path(what=TALK):
    """The desktop shortcut that starts a dictation, or the one that swaps; a free place for it when there is none yet."""
    paths = Gio.Settings.new(KEYS).get_strv("custom-keybindings")
    for path in paths:
        if what in Gio.Settings.new_with_path(KEYS + ".custom-keybinding", path).get_string("command"):
            return path
    n = 0
    while f"{KEY_DIR}custom{n}/" in paths:
        n += 1
    return f"{KEY_DIR}custom{n}/"


def shortcut_settings(what=TALK):
    return Gio.Settings.new_with_path(KEYS + ".custom-keybinding", shortcut_path(what))


def _command(what):
    return f"/usr/bin/python3 {shlex.quote(str(Path(__file__).with_name(SWAP)))}" if what == SWAP else f"{VOXTYPE} {' '.join(talk('toggle'))}"


def _point_shortcut():
    """The talking shortcut starts the language that is on. False when the desktop refused."""
    if not Gio.SettingsSchemaSource.get_default().lookup(KEYS, True):
        return True  # another desktop: the person made the shortcut there. Asking for these settings would end the app
    s = shortcut_settings()
    if s.get_string("binding") and s.get_string("command") != _command(TALK):
        s.set_string("command", _command(TALK))
        Gio.Settings.sync()
        return s.get_string("command") == _command(TALK)
    return True


def set_shortcut(accel, what=TALK):
    path, s = shortcut_path(what), shortcut_settings(what)
    s.set_string("name", "Wordkeep, other language" if what == SWAP else "Wordkeep")
    s.set_string("command", _command(what))
    s.set_string("binding", accel)
    keys = Gio.Settings.new(KEYS)
    paths = keys.get_strv("custom-keybindings")
    if path not in paths:
        keys.set_strv("custom-keybindings", paths + [path])


def shortcut_taken(accel, what=TALK):
    """The name of what already uses these keys, or None."""
    source = Gio.SettingsSchemaSource.get_default()
    for sid in ("org.gnome.desktop.wm.keybindings", "org.gnome.shell.keybindings", "org.gnome.mutter.keybindings", KEYS,
                "org.gnome.mutter.wayland.keybindings"):
        schema = source.lookup(sid, True)
        if not schema:
            continue
        s = Gio.Settings.new(sid)
        for key in schema.list_keys():
            v = s.get_value(key)
            if v.get_type_string() == "as" and key != "custom-keybindings" and \
                    accel.lower() in (x.lower().replace("<primary>", "<control>") for x in v.unpack()):
                return key.replace("-", " ")
    ours = shortcut_path(what)
    for path in Gio.Settings.new(KEYS).get_strv("custom-keybindings"):
        if path != ours:
            s = Gio.Settings.new_with_path(KEYS + ".custom-keybinding", path)
            if s.get_string("binding").lower().replace("<primary>", "<control>") == accel.lower():
                return s.get_string("name")
    return None


def _shell():
    """GNOME Shell's settings, or None on another desktop. Asking for settings that are not installed would end the program."""
    source = Gio.SettingsSchemaSource.get_default()
    return Gio.Settings.new("org.gnome.shell") if source and source.lookup("org.gnome.shell", True) else None


def overlay_on():
    s = _shell()
    return bool(s) and OVERLAY in s.get_strv("enabled-extensions")


def set_overlay(on):
    """False when the desktop does not take it, for example because it is locked."""
    s = _shell()
    if not s:
        return False
    now = [x for x in s.get_strv("enabled-extensions") if x != OVERLAY]
    return s.set_strv("enabled-extensions", now + ([OVERLAY] if on else []))


def _call(name, path, interface, method, args, wait, done):
    """Asks a part of the desktop. done(answer, None) or done(None, error)"""
    def said(bus, result):
        try:
            answer = bus.call_finish(result).unpack()
        except GLib.Error as e:
            done(None, e)
        else:
            done(answer, None)

    def ready(_source, result):
        try:
            bus = Gio.bus_get_finish(result)
        except GLib.Error as e:
            done(None, e)
        else:
            bus.call(name, path, interface, method, args, None, Gio.DBusCallFlags.NO_AUTO_START, wait, None, said)
    Gio.bus_get(Gio.BusType.SESSION, None, ready)


def bar_waits(done):
    """Is the bar switched on, but not known to GNOME yet? It looks for new extensions only when the person logs in. done(yes or no)
    On another desktop, or without an answer, there is nothing to ask for."""
    if overlay_on():
        _call("org.gnome.Shell", "/org/gnome/Shell", "org.gnome.Shell.Extensions", "GetExtensionInfo", GLib.Variant("(s)", (OVERLAY,)), 5000,
              lambda answer, _error: done(answer is not None and not answer[0] and overlay_on()))  # it may be off by now
    else:
        done(False)


def log_out(failed):
    """GNOME's own question about logging out, which also names apps with unsaved work. It may stay open for as long as the person likes."""
    _call("org.gnome.SessionManager", "/org/gnome/SessionManager", "org.gnome.SessionManager", "Logout", GLib.Variant("(u)", (0,)), GLib.MAXINT,
          lambda _answer, error: failed() if error and "cancel" not in error.message.lower() else None)


def prefs():
    try:
        return json.loads(PREFS.read_text())
    except (OSError, ValueError):
        return {}


def set_pref(key, value):
    """The swap keys write here too, so only one at a time reads and writes."""
    with open(PREFS.with_name(".app.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        write(PREFS, json.dumps({**prefs(), key: value}))


# ---- feedback

def issue(template, **fields):
    """The address of a new issue with the fields of its form filled in. The person reads and sends it themselves."""
    return f"{HOMEPAGE}/issues/new?" + urlencode({"template": template, **{k: v for k, v in fields.items() if v}})


def system():
    """The parts of this computer a bug report needs, and nothing about the person: 'Ubuntu 26.04 LTS, GNOME Shell 50.1, wayland'."""
    try:
        name = platform.freedesktop_os_release().get("PRETTY_NAME", "Linux")
    except OSError:
        name = "Linux"
    return ", ".join(filter(None, (name, _said(["gnome-shell", "--version"]), os.environ.get("XDG_SESSION_TYPE"))))


def _said(args):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def engine():
    return _said([VOXTYPE, "--version"]).removeprefix("voxtype ")
