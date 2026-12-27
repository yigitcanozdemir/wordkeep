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
    """What is older than a week goes, then the oldest until the rest fits."""
    now, room = now or time.time(), MOST
    files = []
    for f in FOLDER.glob("*.flac"):
        try:
            files.append((f.stat().st_mtime, f.stat().st_size, f))
        except OSError:
            continue
    for at, size, f in sorted(files, reverse=True):
        room -= size
        if room < 0 or now - at > DAYS * 86400:
            f.unlink(missing_ok=True)
    for f in FOLDER.glob(".*.part"):  # the computer was switched off in the middle
        try:
            if now - f.stat().st_mtime > 7200:
                f.unlink()
        except OSError:
            continue


def state():
    try:
        return (Path(os.environ["XDG_RUNTIME_DIR"]) / "voxtype/state").read_text(encoding="utf-8").strip()
    except (OSError, KeyError):
        return "off"


def entry(start):
    """The dictation that began just before we did, as the history has it. None while it is not there."""
    best = None
    for f in sorted(HISTORY.glob("*.jsonl"))[-2:]:
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines()[-20:]:
            try:
                d = json.loads(line)
                late = start - dt.datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", d["ts_start"])).timestamp()
            except (ValueError, KeyError, TypeError):
                continue
            if -.2 < late < 3 and (best is None or late < best[0]):
                best = late, d
    return best and best[1]


def stays(d):
    return bool(d) and re.fullmatch(r"[\w-]+", str(d.get("id"))) is not None and d.get("outcome") not in ("cancelled", "no_speech", "empty")


def find(start, patience=5):
    """Waits until the dictation is written. When the engine rests and there is still nothing, there will be nothing."""
    rest, end = None, time.time() + 900
    while time.time() < end:
        d = entry(start)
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
    os.umask(0o077)
    FOLDER.mkdir(parents=True, exist_ok=True, mode=0o700)
    part = FOLDER / f".{int(start * 1000)}.part"
    try:
        # an hour is the longest dictation there is
        sound = subprocess.Popen(["timeout", "3700", "parecord", "--channels=1", "--rate=16000", "--format=s16le", "--file-format=flac", str(part)],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            while sound.poll() is None and (state() in ("recording", "streaming") or time.time() - start < .5):
                time.sleep(.05)
        finally:
            if sound.poll() is None:
                sound.terminate()
            sound.wait(5)
        d = find(start)
        if stays(d) and wanted():
            part.rename(FOLDER / f"{d['id']}.flac")
    finally:
        part.unlink(missing_ok=True)
        tidy_up()


if __name__ == "__main__":
    tidy_up() if "--tidy" in sys.argv else record()
