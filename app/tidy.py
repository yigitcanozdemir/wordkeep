"""The clean-up model Wordkeep runs itself: what is on offer, getting it, and the service it runs in (ADR-0007)."""
import hashlib
import http.client
import json
import os
import shutil
import socket
import tarfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from gi.repository import GLib

import models
import store
from words import tr

DATA = store.HOME / ".local/share/wordkeep-models"  # not "wordkeep": that name may be the app itself, when it runs from its source
FILES = DATA / "models"
SOCKET = Path(GLib.get_user_runtime_dir()) / "wordkeep/tidy.sock"
SERVICE = "wordkeep-tidy"
UNIT = store.HOME / f".config/systemd/user/{SERVICE}.service"


class File:
    """Something to download, pinned to one version and known by its fingerprint."""
    def __init__(self, url, size, sha256):
        self.url, self.size, self.sha256 = url, size, sha256


BUILD = "b13731"
ENGINE = File(f"https://github.com/ggml-org/llama.cpp/releases/download/{BUILD}/llama-{BUILD}-bin-ubuntu-vulkan-x64.tar.gz",
              29531576, "f0ee3292df6e2fcdf71dafc6469f0f7173689f60d0ded1b3454a0a70fa1510dd")
PROGRAM = DATA / f"llama-{BUILD}/llama-server"


class Model(File):
    """judges: the languages in which it was measured never to take an everyday word for a name. In others it only tidies."""
    def __init__(self, title, about, logo, judges, repo, version, name, size, sha256):
        super().__init__(f"https://huggingface.co/{repo}/resolve/{version}/{name}", size, sha256)
        self.title, self.about, self.logo, self.judges, self.name = title, about, logo, judges.split(), name
        self.file = FILES / name
        self.part = self.file.with_name(name + ".part")

    @property
    def installed(self):
        return self.file.exists()


MODELS = [
    Model("Gemma 4 E4B", "Tidies best, in English and Turkish", "google", "en", "google/gemma-4-E4B-it-qat-q4_0-gguf", "4b4a2c1d584be7264f87aac328a1bc739ce81b6c",
          "gemma-4-E4B_q4_0-it.gguf", 5154941280, "676c35070db6dbe52f93e9c864ee0fba4eddea94b9c875d9cb10daff453fbaee"),
    Model("Qwen3.5 4B", "Best at telling a name from an everyday word", "qwen", "en tr", "ggml-org/Qwen3.5-4B-GGUF", "8d43d974efc48399cb58957ad49c8b26bf5a109c",
          "Qwen3.5-4B-Q4_K_M.gguf", 3032091584, "217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14"),
    Model("Ministral 3 3B", "Good punctuation, a little smaller", "mistral", "en", "mistralai/Ministral-3-3B-Instruct-2512-GGUF", "eb599d408350ea2bb60452cb86be7c7b2fc28227",
          "Ministral-3-3B-Instruct-2512-Q4_K_M.gguf", 2147023008, "9ed150d4367e68df0ac8e1540f6ddc65b42d0ee26378329d1ecbca60f93fc5f8"),
    Model("Qwen3.5 2B", "Small, also without a graphics card. Only tidies", "qwen", "", "unsloth/Qwen3.5-2B-GGUF", "f6d5376be1edb4d416d56da11e5397a961aca8ae",
          "Qwen3.5-2B-Q4_K_M.gguf", 1280835840, "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223"),
]


BESIDE = 3.5 * 10**9  # Cohere 2.0 takes 2.4 GB, and the desktop and what a model needs to work the rest


def best(pc):
    """The one to suggest: the first of the two good ones that fits beside the speech model. None is the simple rules."""
    return next((m for m in MODELS[:2] if m.size + BESIDE <= pc["vram"]), None)


def fits(pc):
    """What to offer at the first start, the best one first. The smallest works on any computer."""
    return [m for m in MODELS if m is MODELS[-1] or m.size + BESIDE <= pc["vram"]]


def model(name):
    return next((m for m in MODELS if m.name == name), None)


# ---- downloads

class Stopped(Exception):
    pass


def fetch(file, to, tell, stopped):
    """Downloads to a part file, goes on where an earlier try ended, and keeps the result only when its fingerprint is right."""
    to.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    part = to.with_name(to.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    if have < file.size:
        if shutil.disk_usage(to.parent).free < file.size - have + 500 * 10**6:
            raise OSError(tr("There is not enough free space on the disk"))
        ask = urllib.request.Request(file.url, headers={"User-Agent": "Wordkeep", **({"Range": f"bytes={have}-"} if have else {})})
        with urllib.request.urlopen(ask, timeout=30) as r, open(part, "ab" if r.status == 206 else "wb") as f:
            have = f.tell()
            while block := r.read(1 << 20):
                if stopped():
                    raise Stopped
                f.write(block)
                have += len(block)
                if have > file.size:
                    break
                tell(have)
    with open(part, "rb") as f:
        right = hashlib.file_digest(f, "sha256").hexdigest() == file.sha256
    if not right:
        part.unlink()
        raise OSError(tr("The download was damaged. Please try again"))
    os.replace(part, to)


_installing = threading.Lock()


def install_engine(tell, stopped):
    with _installing:  # two models can be on their way at once, and both need it
        if not PROGRAM.exists():
            _install_engine(tell, stopped)


def _install_engine(tell, stopped):
    packed = DATA / "engine.tar.gz"
    fetch(ENGINE, packed, tell, stopped)
    fresh = DATA / "engine.new"
    shutil.rmtree(fresh, ignore_errors=True)
    with tarfile.open(packed) as t:
        t.extractall(fresh, filter="data")
    folder = next(p.parent for p in fresh.rglob("llama-server"))
    shutil.rmtree(PROGRAM.parent, ignore_errors=True)
    os.replace(folder, PROGRAM.parent)
    shutil.rmtree(fresh, ignore_errors=True)
    packed.unlink()


class Download:
    """The engine, if it is not there yet, and one model. The same face as models.Download, so the page draws both alike."""

    def __init__(self, m, done):
        self.m, self.done, self.part, self.stopped, self.listeners = m, done, 0.0, False, []
        self.after = []  # others who want to know how it ended
        models.Download.active[m.name] = self
        threading.Thread(target=self.work, daemon=True).start()

    def work(self):
        before = 0 if PROGRAM.exists() else ENGINE.size
        whole = before + self.m.size

        def tell(start):
            def at(have):
                part = (start + have) / whole
                if part - self.part > .004 or part >= 1:
                    self.part = part
                    GLib.idle_add(self.tell)
            return at
        try:
            install_engine(tell(0), lambda: self.stopped)
            if not self.m.installed:  # it can be here without the engine, in a folder from an earlier install
                fetch(self.m, self.m.file, tell(before), lambda: self.stopped)
            ok, message = True, ""
        except Stopped:
            ok, message = False, ""
        except urllib.error.URLError:
            ok, message = False, tr("The download could not be reached. Try again to go on where it ended")
        except Exception as e:  # the person must see a failure, whatever it was
            ok, message = False, str(e)[:140]

        def end():
            models.Download.active.pop(self.m.name, None)
            for tell in (self.done, *self.after):
                tell(ok, message)
        GLib.idle_add(lambda: end() and False)

    def tell(self):
        for f in list(self.listeners):
            f(self.part)
        return False

    def stop(self):
        self.stopped = True


def remove(m):
    if models.moving or models.tidy().get("model") == m.name:
        return False
    for f in (m.file, m.part):
        f.unlink(missing_ok=True)
    return True


# ---- running it

SETTINGS = """# Made by Wordkeep: its own clean-up model. Wordkeep writes this file again when you pick another one.
[Unit]
Description=Wordkeep clean-up model (llama.cpp)
StartLimitIntervalSec=60
StartLimitBurst=3
{condition}
[Service]
ExecStart="{program}" -m "{model}" --host %t/wordkeep/tidy.sock -c 4096 -np 1 --jinja --reasoning-budget 0 --no-ui --no-slots --offline{rest}
Restart=on-failure
RestartSec=3
RuntimeDirectory=wordkeep
RuntimeDirectoryMode=0700
UMask=0077
NoNewPrivileges=yes
RestrictAddressFamilies=AF_UNIX AF_NETLINK
# The graphics driver prepares itself for a model once, which takes up to half a minute. In its usual place games push that out again.
Environment=__GL_SHADER_DISK_CACHE_PATH=%h/.cache/wordkeep __GL_SHADER_DISK_CACHE_SKIP_CLEANUP=1

[Install]
WantedBy=graphical-session.target
"""


REST = 600  # seconds without a dictation


def settings(m):
    """The service for one model. It sleeps by itself, and app/keep.py wakes it when a recording starts."""
    return SETTINGS.format(program=PROGRAM, model=m.file, rest=f" --sleep-idle-seconds {REST}" if store.rests() else "",
                           condition=f"ConditionPathExists={store.PACKAGE}\n" if store.INSTALLED else "")  # it does not run on after Wordkeep was removed


class Line(http.client.HTTPConnection):
    """HTTP over the private socket."""
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(SOCKET))


def ask(path, body=None, timeout=5):
    line = Line("wordkeep", timeout=timeout)
    try:
        line.request("POST" if body else "GET", path, json.dumps(body) if body else None, {"Content-Type": "application/json"})
        r = line.getresponse()
        return r.status, json.loads(r.read())
    finally:
        line.close()


def start(m):
    """Writes the service, starts it and waits until it has answered once: the very first answer can take half a minute."""
    UNIT.parent.mkdir(parents=True, exist_ok=True)
    (store.HOME / ".cache/wordkeep").mkdir(parents=True, exist_ok=True)
    store.write(UNIT, settings(m))
    models._run(["systemctl", "--user", "reset-failed", SERVICE])  # fails when it never failed
    if not all(models._run(["systemctl", "--user", *what])[0] for what in (["daemon-reload"], ["enable", SERVICE], ["restart", SERVICE])):
        return False
    until = time.monotonic() + 90
    while time.monotonic() < until:
        try:
            if ask("/health")[0] == 200:
                body = {"messages": [{"role": "user", "content": "Reply with: ok"}], "max_tokens": 4, "chat_template_kwargs": {"enable_thinking": False}}
                return bool(ask("/v1/chat/completions", body, 60)[1]["choices"])
        except (OSError, ValueError, KeyError, http.client.HTTPException):
            if models._run(["systemctl", "--user", "is-failed", SERVICE])[0]:
                return False
        time.sleep(.3)
    return False


def stop():
    return models._run(["systemctl", "--user", "disable", "--now", SERVICE])[0]


_one = threading.Lock()  # one switch after the other, so the last choice is the one that stays


def wanted():
    """The model picked at the first start, until it is in use or the person chose something else."""
    return model(store.prefs().get("wanted"))


def use(m, done, picked=True):
    """Switches to it once it has answered. When it does not start, what was in use before stays. picked: chosen just now, not at the first start."""
    if picked:
        store.set_pref("wanted", None)

    def work():
        with _one:
            return switch() if picked or wanted() is m else (False, "")

    def switch():
        before = models.tidy()
        if start(m):
            store.set_pref("cleanup", {"kind": "own", "model": m.name, "judges": m.judges})
            models.let_go(before)
            return True, ""
        old = model(before.get("model")) if before["kind"] == "own" else None
        if old:
            start(old)
        else:
            stop()
        return False, tr("{model} did not start on this computer", model=m.title)
    models.background(work, done)


def get(m, done):
    """Downloads it if it is not here, then uses it, unless the person chose another way to tidy meanwhile. done() is always called."""
    store.set_pref("wanted", m.name)

    def here(ok, message):
        if ok:
            use(m, done, picked=False)
        else:
            done(False, message)
    if m.installed and PROGRAM.exists():
        here(True, "")
    else:
        Download(m, here)


def choose(choice):
    """Rules, Ollama or a service: our own model is not needed any more and frees its memory."""
    store.set_pref("wanted", None)
    with _one:
        before = models.tidy()
        store.set_pref("cleanup", choice)
        models.let_go(before)
        if UNIT.exists() and not stop():
            return False, tr("Your choice is saved, but the old model is still running")
        return True, ""


def use_other(choice, done):
    models.background(lambda: choose(choice), done)
