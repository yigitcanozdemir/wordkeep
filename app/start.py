"""The first start on a new computer: settings, names file, shortcut, bar and service. It only adds what is missing."""
import json

import models
import store
import tidy

KEYS = "<Control>space"  # one hand, easy to remember. Super+Space already changes the keyboard language in GNOME

CONFIG = """# Made by Wordkeep. The app changes this file, and so can you.
engine = "{engine}"
state_file = "auto"

[hotkey]
enabled = false  # the desktop's own shortcut starts a dictation

[audio]
device = "default"
sample_rate = 16000
max_duration_secs = 900

[audio.feedback]
enabled = false

[{engine}]
model = "{model}"
on_demand_loading = {loads}  # true: the model leaves the memory after each dictation
{language}
[output]
mode = "paste"
driver_order = ["ydotool", "clipboard"]
modifier_release_timeout_ms = 5000  # Ctrl may still be down from the shortcut
fallback_to_clipboard = true
keep_undelivered_text = true
pre_recording_command = {keeper}  # a copy of the sound, for a week
restore_clipboard = true

[output.notification]
on_transcription = false
on_no_speech = false

[output.post_process]
command = "{cleanup}"
timeout_ms = 30000

[text]
language = "{code}"
filter_filler_words = true
format_numbers = false

[osd]
enabled = false  # Wordkeep has its own bar

[tray]
enabled = false

[history]
enabled = true
retention_days = 30

[vad]
enabled = true  # writes nothing when nobody spoke
backend = "whisper"
model = {detector}
{release}"""

_made = []  # the settings this start wrote


def needed():
    return store.OURS and not store.CONFIG.exists()


def write_settings(engine, model, code="en"):
    """The settings and an empty list of names. Tidying starts with simple rules, which need no other program."""
    store.CONFIG.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not store.TERMS.exists():
        store.write(store.TERMS, "# One name a line. After = come the ways it is misheard, with commas between.\n")
    if not store.CONFIG.exists():
        # Also over a choice from an earlier install: it could be an online service, and that is not what was picked now.
        store.set_pref("cleanup", {"kind": "rules"})
        store.set_pref("wanted", None)
        if not store.set_languages([code], code):  # also for English: an earlier try may have left another one
            return False
        rests = store.prefs().get("free_memory") is not False
        store.set_pref("free_memory", rests)
        store.set_pref("rested", {engine: None} if rests else {})  # switching it off removes our setting again
        how = dict(models.rest(engine, {})) if rests else {}
        _made.append(CONFIG.format(loads=how.get(f"{engine}.on_demand_loading", "false"), release=f"\n[inference]\n{models.OURS}\n" if models.RELEASE in how else "",
            engine=engine, model=model, code=code, keeper=json.dumps(models.KEEPER, ensure_ascii=False), detector=json.dumps(str(models.DETECTOR), ensure_ascii=False), language="" if engine == "parakeet" else f'language = "{code}"\n',
            cleanup=store.CLEANUP if code == "en" else f"{store.CLEANUP} --language {code}"))
        store.write(store.CONFIG, _made[-1])
    return True


def take_shortcut(accel=KEYS):
    """Sets the keys unless there are some already. Returns the name of what uses them when they are taken."""
    if store.shortcut_settings().get_string("binding"):
        return None
    used = store.shortcut_taken(accel)
    if not used:
        store.set_shortcut(accel)
    return used


def show_bar():
    """GNOME finds a newly installed extension only at the next login, so the wish is noted now."""
    if not store.overlay_on():
        store.set_overlay(True)


def switch_on(done):
    """Starts the engine now and at every login. When it does not start, the settings go again, so the next start asks once more."""
    def work():
        if _made and tidy.UNIT.exists():
            tidy.stop()  # a clean-up model of an earlier install. The one picked now starts later
        ok, why = models.start_engine()
        if not ok and _made and store.CONFIG.exists() and store.CONFIG.read_text(encoding="utf-8") == _made[-1]:
            store.CONFIG.unlink()  # only what we wrote, and nobody changed
        return ok, why
    models.background(work, done)
