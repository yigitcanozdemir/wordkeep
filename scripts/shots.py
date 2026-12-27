"""Runs inside the hidden desktop that shots.sh makes. Do not run it on its own."""
import datetime as dt
import json
import math
import os
import random
import subprocess
import sys
import time
from pathlib import Path

NAME, LOOK, SIZE, OUT = sys.argv[1:5]
HOME, RUN = Path(os.environ["HOME"]), Path(os.environ["XDG_RUNTIME_DIR"])
if "tmp" not in HOME.parts[1:2] and not str(HOME).startswith(os.environ.get("TMPDIR", "/tmp")):
    sys.exit("shots.py only runs in the temporary home that shots.sh makes")

SAID = {  # days ago: [(time, seconds, text, what was heard when a name was fixed)]
    0: [("09:12", 14, "Move the weekly call to Thursday at ten, and tell Maya I will bring the numbers.", None),
        ("09:40", 38, "The backup job on Hetzner failed again last night. I think the disk is full, so let us clean the old snapshots first and then run it by hand.", ("Hetzner", "hats nur")),
        ("10:05", 9, "Can you check why the Postgres tests are slow today?", ("Postgres", "post grass")),
        ("10:31", 21, "Thanks for the photos. The second one is my favourite, the light on the water is really really nice.", None)],
    1: [("08:50", 52, "Add a short note to the readme about the new shortcut. Keep it simple, two sentences are enough.", None),
        ("17:45", 30, "Dinner at seven works for me. I will pick up bread on the way.", None)],
    3: [("11:00", 300, "First idea for the talk: start with the problem, then show the demo, and leave the numbers for the end.", None)],
}
NAMES = ["Claude Code = cloud code, clod code", "Postgres = post grass", "Hetzner = hats nur, hetsner", "FastAPI = fast api",
         "GitHub = git hub", "Next.js = next js", "Maya", "Figma", "TypeScript", "Docker", "Obsidian", "Blender"]


def demo():
    history, config = HOME / ".local/share/voxtype/history", HOME / ".config/voxtype"
    history.mkdir(parents=True)
    config.mkdir(parents=True)
    (config / "terms.txt").write_text("\n".join(NAMES) + "\n")
    today = dt.datetime.now().astimezone()
    n = 0
    for ago, items in SAID.items():
        day = today - dt.timedelta(days=ago)
        with open(history / f"{day:%Y-%m-%d}.jsonl", "w") as f:
            for at, seconds, text, fixed in items:
                n += 1
                start = day.replace(hour=int(at[:2]), minute=int(at[3:]), second=0, microsecond=0)
                f.write(json.dumps({"id": str(n), "ts_start": start.isoformat(), "text": text, "audio_ms": seconds * 1000,
                                    "raw_text": text.replace(*fixed) if fixed else text, "outcome": "delivered"}) + "\n")


def call(dest, path, method, *args):
    return subprocess.run(["gdbus", "call", "--session", "--dest", dest, "--object-path", path, "--method", method, *args],
                          capture_output=True, text=True, timeout=10).stdout


def shell(js):
    return call("org.gnome.Shell", "/org/gnome/Shell", "org.gnome.Shell.Eval", js)


def shot(what):
    call("org.gnome.Shell.Screenshot", "/org/gnome/Shell/Screenshot", "org.gnome.Shell.Screenshot.Screenshot",
         "false", "false", f"{OUT}/{NAME}-{what}.png")


def window():
    """Walks through the pages, then ends."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
    import store
    import wordkeep
    from gi.repository import GLib
    store.set_shortcut("<Control>space")
    app = wordkeep.App()

    def live():
        app.win.go("history")
        (RUN / "voxtype/state").write_text("recording")
        app.win.tile.refresh()
        random.seed(4)
        for i in range(200):
            app.win.tile.voice.add(max(.05, abs(math.sin(i / 7)) * random.random()))

    def end():
        (RUN / "voxtype/state").write_text("idle")
        app.quit()

    def settings_end():
        a = app.win.settings_scroll.get_vadjustment()
        a.set_value(a.get_upper())
    steps = [("history", lambda: app.win.look(LOOK)), ("names", lambda: app.win.go("names")), ("settings", lambda: app.win.go("settings")),
             ("settings-end", settings_end), ("listening", live)]
    at = 1500
    for what, act in steps:
        GLib.timeout_add(at, lambda act=act: act() and False)
        GLib.timeout_add(at + 700, lambda what=what: shot(what) and False)
        at += 1300
    GLib.timeout_add(at, end)
    app.run(["wordkeep"])


demo()
(RUN / "voxtype/state").write_text("idle")
subprocess.run(["gsettings", "set", "org.gnome.shell", "enabled-extensions", "['wordkeep@wordkeep.local']"], check=True)
desktop = subprocess.Popen(["gnome-shell", "--headless", "--wayland", "--no-x11", "--virtual-monitor", SIZE, "--unsafe-mode"])
try:
    for _ in range(60):
        time.sleep(.25)
        if "true" in shell("Main.overview.hide()"):
            break
    else:
        sys.exit("the hidden desktop did not start")
    time.sleep(1)
    os.environ["WAYLAND_DISPLAY"] = next(p.name for p in RUN.glob("wayland-*") if not p.name.endswith(".lock"))
    window()
    time.sleep(.5)
    (RUN / "voxtype/state").write_text("recording")
    time.sleep(1.2)
    shell("let e=Main.extensionManager.lookup('wordkeep@wordkeep.local').stateObj;"
          "for(let i=0;i<30;i++)e._level(JSON.stringify({peak:Math.abs(Math.sin(i/3))*0.5*((i*7%5)+1)/5}))")
    shot("overlay")
finally:
    desktop.terminate()
