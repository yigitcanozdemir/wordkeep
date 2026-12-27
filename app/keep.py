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
import time
import tomllib
from pathlib import Path

HOME = Path.home()
FOLDER = HOME / ".local/share/wordkeep-recordings"
HISTORY = HOME / ".local/share/voxtype/history"
SETTINGS = HOME / ".config/voxtype"
TROUBLE = FOLDER / "trouble"  # there while the last one could not be kept. Settings says so
DAYS, MOST = 7, 500 * 10**6  # at 11 KB a second, about 13 hours


def wanted():
    """Off means off, and saving nothing means no sound either."""
    try:
        prefs = json.loads((SETTINGS / "app.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        prefs = {}
    history = tomllib.loads((SETTINGS / "config.toml").read_text(encoding="utf-8")).get("history", {})
    return prefs.get("recordings", True) is True and history.get("enabled") is True and not history.get("paused")


def tidy_up(now=None):
    """What is older than a week goes, then the oldest until the rest fits. False when something could not be deleted."""
    now, room, good = now or time.time(), MOST, True
    files = []
    for f in [*FOLDER.glob("*.flac"), *FOLDER.glob(".*.part")]:
        try:
            files.append((f.stat().st_mtime, f.stat().st_size, f))
        except OSError:
            continue  # just finished or deleted
    for at, size, f in sorted(files, reverse=True):
        half = f.suffix == ".part"  # after two hours the computer was switched off in the middle
        room -= 0 if half else size
        if now - at > 7200 if half else room < 0 or now - at > DAYS * 86400:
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


def record():
    start = time.time()
    if not wanted():
        return
    before = {d.get("id") for d in lines()}
    os.umask(0o077)
    FOLDER.mkdir(parents=True, exist_ok=True, mode=0o700)
    part = FOLDER / f".{int(start * 1000)}.part"
    good = True
    try:
        # An hour is the longest dictation there is. Without the latency it hands over the sound in big pieces, and the last one is lost.
        sound = subprocess.Popen(["timeout", "3700", "parecord", "--latency-msec=30", "--channels=1", "--rate=16000", "--format=s16le", "--file-format=flac", str(part)],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            while sound.poll() is None and (state() in ("recording", "streaming") or time.time() - start < .5):
                time.sleep(.05)
            time.sleep(.1)
        finally:
            good = sound.poll() is None  # it only ends when we say so
            if good:
                sound.terminate()
            sound.wait(5)
        d = find(start, before)
        if good and stays(d) and wanted():
            part.rename(FOLDER / f"{d['id']}.flac")
    except FileNotFoundError:
        good = not wanted()  # deleted meanwhile, because somebody switched it off
    except (OSError, subprocess.TimeoutExpired):
        good = False
    finally:
        part.unlink(missing_ok=True)
        TROUBLE.unlink(missing_ok=True) if tidy_up() and good else TROUBLE.touch()


if __name__ == "__main__":
    tidy_up() if "--tidy" in sys.argv else record()
