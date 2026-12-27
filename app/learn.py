"""Learns how names come out in the person's own voice: they read each one in three short sentences.

A recording exists only until it is turned into text. What is kept is the words the speech model wrote.
"""
import os
import struct
import subprocess
import tempfile
import threading
from pathlib import Path

import models
import store

SENTENCES = {
    "en": ("I talked about {} yesterday.", "We really like {} here.", "Tell me more about {} please."),
    "tr": ("Dün {} hakkında konuştuk.", "Burada {} çok seviliyor.", "Bana {} hakkında bilgi ver."),
}
HEADER = 44  # bytes before the sound in a WAV file


def sentences():
    """In the language that is on. Where we have none, the name is read on its own, three times."""
    return SENTENCES.get(store.language(), ("{}",) * 3)


def heard(sentence, text, name, code=None):
    """What was written where the name was: "" when it was right, None when the sentence is not clear enough to tell."""
    code = code or store.language()

    def plain(word):
        return store.plain(word, code)
    before, after = ([plain(w) for w in part.split() if plain(w)] for part in sentence.split("{}"))
    words = [plain(w) for w in text.split() if plain(w)]
    if not before and not after:
        right = "".join(words) == "".join(plain(w) for w in name.split())
        return "" if right else " ".join(words) if 0 < len(words) <= 5 else None
    # A word or two around the name may be misheard as well, so look near the place where it should be.
    start = next((i + 1 for i in range(max(0, len(before) - 2), min(len(words), len(before) + 1)) if words[i] == before[-1]), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(words)) if words[i] == after[0]), None)
    if end is None or end - start > 5:
        return None
    middle = words[start:end]
    return "" if "".join(middle) == "".join(plain(w) for w in name.split()) else " ".join(middle)


def sort(forms, code=None):
    """(unusual ones, everyday ones), each once. Unusual words mean nothing else; everyday ones need the sentence to fit."""
    forms = list(dict.fromkeys(f for f in forms if f))
    return [f for f in forms if not store.everyday(f, code)], [f for f in forms if store.everyday(f, code)]


def keep(name, forms, what="", code=None):
    """Adds them to the name, in the language they were read in. Everyday words are left out when nobody said what the name is.
    Returns how many were added."""
    unusual, common = sort(forms, code)
    there = {n.lower(): (n, heard) for n, heard in store.names(code).items()}
    name, known = there.get(name.lower(), (name, []))
    had, fit = store.about(name, code)
    what = what.strip() or had
    new = [f for f in unusual + (common if what else []) if f not in known]
    if new or name.lower() not in there:
        store.save_name(name, known + new, what=what, fit=fit | {f for f in new if f in common}, code=code)
    return len(new)


class Recording:
    """One sentence from the microphone that dictation uses."""
    pending = set()  # not deleted yet

    def __init__(self, engine=()):
        """engine: the words for the model to use. Fixed for a whole round, because the language can be swapped meanwhile."""
        fd, path = tempfile.mkstemp(prefix="wordkeep-", suffix=".wav", dir=store.RUN if store.RUN.is_dir() else None)
        os.close(fd)
        self.path, self.seen, self.engine = Path(path), HEADER, engine
        self.pending.add(self)
        source = store.microphone()
        env = {**os.environ, **({"PULSE_SOURCE": source} if source else {})}
        try:
            self.proc = subprocess.Popen(["timeout", "60", "parecord", "--latency-msec=30", "--channels=1", "--rate=48000", "--format=s16le", "--file-format=wav", path], env=env,
                                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            self.path.unlink(missing_ok=True)
            self.pending.discard(self)
            raise

    def level(self):
        """The loudest moment since the last look, 0 to 1."""
        try:
            with open(self.path, "rb") as f:
                f.seek(self.seen)
                sound = f.read(96000)
        except OSError:
            return 0.0
        sound = sound[:len(sound) // 2 * 2]
        self.seen += len(sound)
        return max((abs(v) for v in struct.unpack(f"<{len(sound) // 2}h", sound)), default=0) / 32768

    def drop(self):
        self.path.unlink(missing_ok=True)
        self.pending.discard(self)
        if self.proc.poll() is None:
            self.proc.terminate()
            self.last = threading.Thread(target=self.gone)  # the app does not end before it, and the window does not wait for it
            self.last.start()

    def gone(self):
        """A recorder that had only just started makes the file again while it ends."""
        try:
            self.proc.wait(2)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.path.unlink(missing_ok=True)

    @classmethod
    def drop_all(cls):
        """The app closes, perhaps while the last ones are still being turned into text."""
        for r in list(cls.pending):
            r.drop()

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
        self.proc.wait(timeout=5)

    def text(self):
        """Ends it and returns what the speech model wrote. Slow: not for the interface thread. The recording is always deleted."""
        try:
            self.stop()
            return models.transcribe(self.path, self.engine)
        finally:
            self.drop()


def later(recording, done):
    """done(text or None, reason) from another thread."""
    def work():
        try:
            done(recording.text(), "")
        except Exception as e:
            done(None, str(e) or type(e).__name__)
    threading.Thread(target=work, daemon=True).start()
