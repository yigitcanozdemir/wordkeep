"""Keeps the sound of a dictation for a week, so it can be heard and written again.

Voxtype runs this when a recording starts (output.pre_recording_command) and deletes its own recording once it is written.
So this makes a second one from the same microphone. It stays only if the dictation arrives in the history: not one that was
cancelled, that was said into a password manager, or that was made while saving is off.
Standard library only, and never in the way of the dictation: whatever goes wrong here, there is just nothing to listen to.
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import threading
import time
import tomllib
from pathlib import Path

HOME = Path.home()
FOLDER = HOME / ".local/share/wordkeep-recordings"
HISTORY = HOME / ".local/share/voxtype/history"
SETTINGS = HOME / ".config/voxtype"
TROUBLE = SETTINGS / "recording-trouble"  # there while the last one could not be kept. Settings says so
DAYS, MOST = 7, 500 * 10**6  # at 33 KB a second, about 4 hours


def settings():
    return tomllib.loads((SETTINGS / "config.toml").read_text(encoding="utf-8"))


def wanted():
    """Off means off, and saving nothing means no sound either."""
    try:
        prefs = json.loads((SETTINGS / "app.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        prefs = {}
    history = settings().get("history", {})
    return prefs.get("recordings", True) is True and history.get("enabled") is True and not history.get("paused")


def same_microphone():
    """Voxtype can be told to use a device by its ALSA name, which nothing here can open for sure. Better no sound than another microphone's."""
    return (settings().get("audio", {}).get("device") or "default") in ("default", "pulse", "pipewire")


def known():
    """The text of the last days in the history, or None when it cannot be read just now."""
    try:
        return "".join(f.read_text(encoding="utf-8", errors="replace") for f in HISTORY.glob("*.jsonl"))
    except OSError:
        return None


def tidy_up(now=None):
    """What is older than a week or has left the history goes, then the oldest until the rest fits. False when something could not be deleted."""
    now, room, good = now or time.time(), MOST, True
    files, said = [], known() if FOLDER.is_dir() else None
    for f in [*FOLDER.glob("*.flac"), *FOLDER.glob(".*.part")]:
        try:
            files.append((f.stat().st_mtime, f.stat().st_size, f))
        except OSError:
            continue  # just finished or deleted
    for at, size, f in sorted(files, reverse=True):
        half = f.suffix == ".part"  # after two hours the computer was switched off in the middle
        old = now - at > (7200 if half else DAYS * 86400) or not half and said is not None and f'"{f.stem}"' not in said
        room -= 0 if half or old else size
        if old or not half and room < 0:
            try:
                f.unlink(missing_ok=True)
            except OSError:
                good = False
    return good


def lines():
    """The newest dictations in the history."""
    for f in sorted(HISTORY.glob("*.jsonl"))[-2:]:
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines()[-20:]:
            try:
                yield json.loads(line)
            except ValueError:
                continue


def state():
    try:
        return (Path(os.environ["XDG_RUNTIME_DIR"]) / "voxtype/state").read_text(encoding="utf-8").strip() or "idle"
    except (OSError, KeyError):
        return "off"


def entry(start, before=()):
    """The dictation that began just before we did, as the history has it. None while it is not there, or when it is not clear.
    before: the ones that were there when we began, so a quick second dictation never gets the first one's place."""
    found = []
    for d in lines():
        try:
            late = start - dt.datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", d["ts_start"])).timestamp()
        except (ValueError, KeyError, TypeError):
            continue
        if d.get("id") not in before and -.2 < late < 1.5:
            found.append(d)
    return found[0] if len(found) == 1 else None


def stays(d):
    return bool(d) and re.fullmatch(r"[\w-]+", str(d.get("id"))) is not None and d.get("outcome") not in ("cancelled", "no_speech", "empty")


def find(start, before=(), patience=5):
    """Waits until the dictation is written. When the engine rests and there is still nothing, there will be nothing."""
    rest, end = None, time.time() + 900
    while time.time() < end:
        d = entry(start, before)
        if d:
            return d
        rest = (rest or time.time()) if state() in ("idle", "off", "stopped") else None
        if rest and time.time() - rest > patience:
            return None
        time.sleep(.25)
    return None


def talk(start, alive):
    """Waits until this dictation ends. It may take a moment to begin, but once it has, the first pause is the end:
    the next one can start right after it, and may be private."""
    begun = False
    while alive():
        now = state() in ("recording", "streaming")
        if not now and (begun or time.time() - start > .5):
            return
        begun = begun or now
        time.sleep(.03)


def record(start):
    """True when all went well, also when there is nothing to keep."""
    if not wanted():
        return True
    if not same_microphone():
        return False
    before = {d.get("id") for d in lines()}
    os.umask(0o077)
    FOLDER.mkdir(parents=True, exist_ok=True, mode=0o700)
    part = FOLDER / f".{int(start * 1000)}.part"
    try:
        # 48 kHz is for the ear: a model needs only 16, but then a voice sounds like a phone call.
        # An hour is the longest dictation there is. Without the latency it hands over the sound in big pieces, and the last one is lost.
        sound = subprocess.Popen(["timeout", "3700", "parecord", "--latency-msec=30", "--channels=1", "--rate=48000", "--format=s16le", "--file-format=flac", str(part)],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            talk(start, lambda: sound.poll() is None)
        finally:
            good = sound.poll() is None  # it only ends when we say so
            if good:
                sound.terminate()
            sound.wait(5)
        if good and stays(d := find(start, before)) and wanted():
            part.rename(FOLDER / f"{d['id']}.flac")
        return good
    except FileNotFoundError:
        return not part.exists()  # deleted meanwhile, because somebody wanted all of them gone
    finally:
        part.unlink(missing_ok=True)


def wake():
    """The clean-up model may sleep. It wakes while the person talks, so its first answer does not come late."""
    try:
        prefs = json.loads((SETTINGS / "app.json").read_text(encoding="utf-8"))
        choice = prefs.get("cleanup") or {}
        if prefs.get("free_memory") is not True or "cleanup.py" not in (settings().get("output", {}).get("post_process", {}).get("command") or ""):
            return
        import http.client  # only for those who need it: this program must start at once
        import socket
        if choice.get("kind") == "own":
            def ask(path, body=None):
                line = http.client.HTTPConnection("wordkeep", timeout=60)
                line.sock = socket.socket(socket.AF_UNIX)
                line.sock.settimeout(60)
                try:
                    line.sock.connect(os.path.join(os.environ["XDG_RUNTIME_DIR"], "wordkeep/tidy.sock"))
                    line.request("POST" if body else "GET", path, json.dumps(body) if body else None, {"Content-Type": "application/json"})
                    return json.load(line.getresponse())
                finally:
                    line.close()
            if ask("/props").get("is_sleeping"):  # asking this does not wake it. An awake one is left alone, it remembers the last question
                ask("/v1/chat/completions", {"messages": [{"role": "user", "content": "ok"}], "max_tokens": 1})
        elif choice.get("kind") == "ollama":
            line = http.client.HTTPConnection("127.0.0.1", 11434, timeout=60)
            try:
                line.request("POST", "/api/generate", json.dumps({"model": choice["model"], "keep_alive": "10m", "options": {"num_ctx": 4096}}), {"Content-Type": "application/json"})
                line.getresponse().read()
            finally:
                line.close()
    except Exception:  # then the clean-up wakes it itself
        pass


def main():
    if "--tidy" in sys.argv:
        if not tidy_up():
            TROUBLE.touch()
        return
    good, start = False, time.time()
    threading.Thread(target=wake).start()
    try:
        good = record(start)
    finally:
        good = tidy_up() and good
        TROUBLE.unlink(missing_ok=True) if good else TROUBLE.touch()


if __name__ == "__main__":
    main()
