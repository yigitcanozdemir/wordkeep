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
WORDS = os.environ.get("WORDS", "en")  # the language of the app in the pictures
HOME, RUN = Path(os.environ["HOME"]), Path(os.environ["XDG_RUNTIME_DIR"])
if "tmp" not in HOME.parts[1:2] and not str(HOME).startswith(os.environ.get("TMPDIR", "/tmp")):
    sys.exit("shots.py only runs in the temporary home that shots.sh makes")

SAID = {  # days ago: [(time, seconds, text, what was heard when a name was fixed)]
    0: [("09:12", 14, "Move the weekly call to Thursday at ten, and tell Maya I will bring the numbers.", None),
        ("09:40", 38, "The backup job on Hetzner failed again last night. I think the disk is full, so let us clean the old snapshots first and then run it by hand.", ("Hetzner", "hats nur")),
        ("10:05", 9, "Can you check why the Postgres tests are slow today? Then open the scene in blend her.", ("Postgres", "post grass")),
        ("10:31", 21, "Thanks for the photos. The second one is my favourite, the light on the water is really really nice.", None)],
    1: [("08:50", 52, "Add a short note to the readme about the new shortcut. Keep it simple, two sentences are enough.", None),
        ("17:45", 30, "Dinner at seven works for me. I will pick up bread on the way.", None)],
    3: [("11:00", 300, "First idea for the talk: start with the problem, then show the demo, and leave the numbers for the end.", None)],
}
NAMES = ["Claude Code = cloud code, clod code", "Postgres = post grass", "Hetzner = hats nur, hetsner", "FastAPI = fast api",
         "GitHub = git hub", "Next.js = next js", "Maya", "Figma", "TypeScript", "Docker", "Obsidian", "Blender"]


SAID_TR = {
    0: [("09:12", 14, "Haftalık toplantıyı perşembe ona alalım, rakamları ben getiririm.", None),
        ("09:40", 38, "Hetzner yedeği dün gece yine yarım kalmış. Sanırım disk dolmuş, önce eski yedekleri silelim, sonra elle çalıştırırız.", ("Hetzner", "hetsnır")),
        ("10:05", 9, "Postgres testleri bugün neden bu kadar yavaş, bir bakar mısın?", ("Postgres", "pos gres")),
        ("10:31", 21, "Fotoğraflar için teşekkürler. En çok ikincisini sevdim, suyun üstündeki ışık çok çok güzel.", None)],
    1: [("08:50", 52, "Benioku dosyasına yeni kısayol için kısa bir not ekle. Sade olsun, iki cümle yeter.", None),
        ("17:45", 30, "Akşam yedi bana uyar. Gelirken ekmek alırım.", None)],
    3: [("11:00", 300, "Sunum için ilk fikrim şu: önce sorunu anlat, sonra uygulamayı göster, rakamları sona bırak.", None)],
}


def demo():
    history, config = HOME / ".local/share/voxtype/history", HOME / ".config/voxtype"
    history.mkdir(parents=True)
    config.mkdir(parents=True)
    (config / "terms.txt").write_text("\n".join(NAMES) + "\n")
    (config / "app.json").write_text(json.dumps({"words": WORDS}))
    (config / "config.toml").write_text('engine = "cohere"\n\n[cohere]\nmodel = "cohere-transcribe-2.0-Q8_0.gguf"\n\n[history]\nenabled = true\n\n[vad]\nenabled = true\n\n[output]\npre_recording_command = "python3 /made/up/keep.py & # wordkeep"\n')
    models = history.parent / "models"
    models.mkdir()
    for name in ("cohere-transcribe-2.0-Q8_0.gguf", "ggml-small.en.bin"):
        (models / name).touch()
    (RUN / "voxtype/accel.json").write_text('{"state": "gpu"}')
    today = dt.datetime.now().astimezone()
    n = 0
    for ago, items in (SAID_TR if WORDS == "tr" else SAID).items():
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
    import keep
    import learn
    import models
    import store
    import wordkeep
    from gi.repository import GLib, Gtk
    store.set_shortcut("<Control>space")
    models.catch_up = lambda _done: None  # there is no engine here to try new settings with
    models.ollama_models = lambda: [("qwen3.5:4b", 3389983735)]  # not what is on the computer that takes the pictures
    if os.environ.get("GPU"):  # how another card looks
        pc = models.computer()
        models.computer = lambda: {**pc, "gpu": os.environ["GPU"]}
    store.INSTALLED, store.updates = True, lambda: True  # as from the package, with a newer one waiting
    store.update = lambda done: done("0.2.0")
    half = models.LOCAL[3].part  # a download that was stopped
    half.parent.mkdir(parents=True, exist_ok=True)
    with open(half, "wb") as f:
        f.truncate(900 * 10**6)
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

    def app_models():
        return app.win.models_page.tabs

    def app_settings():
        return app.win.settings_tabs

    def name_form():
        app.win.edit_name(app.win.word_buttons["Hetzner"], "Hetzner")

    def teach_form():
        app.win.popover.popdown()
        app.win.teach(app.win.word_buttons["Postgres"], app.win.all[0], "post grass", "Postgres")

    def read_form():
        app.win.popover.popdown()
        app.win.read_aloud("Hetzner", "Siobhan", "Nguyen")

    def reading():
        class Quiet:  # no microphone in a hidden desktop
            level = staticmethod(lambda: random.random() ** 3 * .5)
            drop = drop_all = staticmethod(lambda: None)

            def __init__(self, *_):
                pass
        learn.Recording = Quiet
        app.win.read_page.begin()

    def read_end():
        page = app.win.read_page
        page.stop()
        page.forms = {"Hetzner": ["", ""], "Siobhan": ["shivon", "shavon"], "Nguyen": ["wind"]}
        page.show_result()

    def welcome_names():
        class Slow:  # nothing is downloaded in a hidden desktop
            def __init__(self, m, _done):
                self.listeners = self
                self.m = m

            def append(self, tell):
                tell(.43)
        app.win.welcome_page.model = models.LOCAL[1]
        models.Download = Slow
        app.win.welcome_page.fetch()
        app.win.welcome_page.words.take("Maya, Hetzner, Claude Code")

    def key_form():
        app.win.models_page.online_form(app.win.models_page.tabs, models.ONLINE[0])

    def offer():
        app.win.stack.get_visible_child().get_vadjustment().set_value(330)

    def bottom():
        scroll = app.win.models_page.get_ancestor(Gtk.ScrolledWindow).get_vadjustment()
        scroll.set_value(scroll.get_upper())

    def mic_form():
        class Said:  # no microphone in a hidden desktop
            level, drop, stop, path, engine = staticmethod(lambda: random.random() ** 3 * .5), staticmethod(lambda: None), staticmethod(lambda: None), "", ()

            def __init__(self, *_):
                pass
        real, learn.Recording = learn.Recording, Said
        models.transcribe = lambda *_: "Bu akşam yedide buluşalım mı?" if WORDS == "tr" else "Shall we meet at seven tonight?"
        app.win.try_microphone(app.win.settings_tabs)
        learn.Recording = real

    def mic_done():
        app.win.popover.get_child().finish()

    def two():
        with open(store.CONFIG, "a") as f:
            f.write('\n[profiles.wordkeep-tr]\nengine = "gguf"\nmodel = "Qwen3-ASR-1.7B-Q8_0.gguf"\nlanguage = "tr"\n')
        store.set_languages(["en", "tr"], "tr")
        store.set_shortcut("<Control><Alt>space", store.SWAP)
        app.win.language_changed()
        tab(sets(), "Languages")

    def pick():
        """The open list of languages, which is a window of its own."""
        def find(w):
            while w:
                if isinstance(w, Gtk.DropDown) and w.get_enable_search():
                    return w
                found = find(w.get_first_child())
                if found:
                    return found
                w = w.get_next_sibling()
        find(app.win.settings_body).emit("activate")

    def online_text():
        """The voice stays here and the text is tidied by a service: the window has to say so."""
        with open(store.CONFIG, "a") as f:
            f.write('post_process_command = "cleanup.py --language tr"\n')
        store.set_pref("cleanup", {"kind": "online", "service": "groq", "model": "llama-3.1-8b-instant"})
        app.win.prefs_seen()

    def other():
        """Models of the language that is not on."""
        tab(sets(), "Talking")
        app.win.go("models")
        pages().choose("here")
        app.win.models_page.speech.choose("en")
        app.win.models_page.get_ancestor(Gtk.ScrolledWindow).get_vadjustment().set_value(0)

    def second():
        """A second language that still needs its model, though another one here speaks it."""
        (HOME / ".local/share/voxtype/models/ggml-small.bin").touch()
        app.win.go("settings")
        tab(sets(), "Languages")
        page = app.win.settings_body.get_first_child()
        page.language(1, "fi")

    def tab(tabs, key):
        app.win.popover and app.win.popover.popdown()
        tabs.choose(key)
    pages, sets = app_models, app_settings
    def again_form():
        keep.FOLDER.mkdir()
        (keep.FOLDER / "4.flac").write_bytes(b"x")
        app.win.reload()
        row = app.win.list.get_first_child()
        while not hasattr(row, "again"):
            row = row.get_next_sibling()
        row.again.emit("clicked")

    def again_done():
        models.write_again = lambda *_: "Fotoğraflar için teşekkürler. En çok ikincisini sevdim." if WORDS == "tr" else "Thanks for the photos. The second one is my favourite, the light on the water is really nice."
        app.win.popover.get_child().write(models.LOCAL[0])

    def bar_note():
        store.bar_waits = lambda done: done(True)
        app.win.look_for_bar()

    steps = [("history", lambda: app.win.look(LOOK)), ("log-out", bar_note), ("offer", lambda: (app.win.bar_note.set_visible(False), offer())), ("again", again_form), ("again-done", again_done), ("names", lambda: (app.win.popover.popdown(), app.win.go("names"))), ("name", name_form), ("teach", teach_form), ("read", read_form), ("reading", reading), ("read-end", read_end), ("models", lambda: (app.win.popover and app.win.popover.popdown(), app.win.go("models"))),
             ("models-end", lambda: bottom()), ("models-online", lambda: tab(pages(), "online")), ("key", key_form), ("models-tidy", lambda: tab(pages(), "tidy")), ("models-tidy-end", lambda: bottom()),
             ("settings", lambda: app.win.go("settings")), ("mic", mic_form), ("mic-done", mic_done), ("settings-languages", lambda: (app.win.popover and app.win.popover.popdown(), two())), ("settings-pick", pick), ("settings-second", second), ("models-two", other), ("models-two-on", lambda: app.win.models_page.speech.choose("tr")), ("settings-writing", lambda: (app.win.go("settings"), tab(sets(), "Writing"))),
             ("settings-history", lambda: tab(sets(), "Keeping")), ("settings-app", lambda: tab(sets(), "App")), ("online-text", online_text), ("welcome", lambda: app.win.welcome(True)), ("welcome-names", welcome_names),
             ("listening", lambda: (app.win.welcome(False), live()))]
    at = 1500
    for what, act in steps:
        GLib.timeout_add(at, lambda act=act: act() and False)
        GLib.timeout_add(at + 600, lambda what=what: shot(what) and False)
        at += 950
    GLib.timeout_add(at, end)
    app.run(["wordkeep"])


demo()
(RUN / "voxtype/state").write_text("idle")
for schema, key, value in (("org.gnome.shell", "enabled-extensions", "['wordkeep@wordkeep.local']"),
                           ("org.gnome.desktop.media-handling", "automount", "false"), ("org.gnome.desktop.media-handling", "automount-open", "false")):
    subprocess.run(["gsettings", "set", schema, key, value], check=True)
desktop = subprocess.Popen(["gnome-shell", "--headless", "--wayland", "--no-x11", "--virtual-monitor", SIZE, "--unsafe-mode"])
try:
    for _ in range(60):
        time.sleep(.25)
        if "'done'" in shell("Main.layoutManager._startingUp ? 'wait' : (Main.overview.hide(), 'done')").replace('"', "'"):
            break
    else:
        sys.exit("the hidden desktop did not start")
    time.sleep(1.5)
    # It has no login screen and says so; that is not what we came to see.
    shell("Main.overview.hide(); Main.messageTray.getSources().forEach(s => s.destroy())")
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
