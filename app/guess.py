"""Did you mean Hetzner? Finds words in History that may be a listed name, where the clean-up was not sure enough to write it.

Only an offer: the person decides, and a no is remembered. For English, like everything that compares sounds.
"""
import difflib
import functools
import importlib.util
import re
from pathlib import Path

# Everyday words must sound exactly like the name, and one word alone in at least so many sounds: "marks" is not Marcus.
# Unusual ones may be further off, but a longer stretch takes more, or a strange word pulls its neighbours in.
SOUND, ALONE, UNUSUAL, STRETCH = 4, 5, .72, .78


@functools.cache
def rules():
    """The clean-up beside this app: what it hears as alike and what it calls a word. Reads the word list, so not on the interface thread."""
    file = Path(__file__).resolve().parents[1] / "cleanup/cleanup.py"
    spec = importlib.util.spec_from_file_location("wordkeep_cleanup", file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ratio(a, b):
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def guess(text, names, refused=()):
    """The likeliest (where it starts in the text, where it ends, the name), or None. names: {name: [heard, ...]}, refused: {(heard, name)}, small letters."""
    c = rules()
    if not c.KNOWN:
        return None
    listed = [(name, c.squash(name.split()), c.sound(name), {c.squash(h.split()) for h in heard}) for name, heard in names.items()]
    listed = [n for n in listed if len(n[1]) >= 4]
    spots = list(re.finditer(r"\S+", text))
    words, best = [m.group() for m in spots], (0, None)
    if len(words) > 3 and sum(c.known(c.norm(w)) for w in words) < len(words) / 2:
        return None  # another language, where every word looks strange
    for i in range(len(words)):
        for n in (1, 2, 3):
            part = words[i:i + n]
            plain = [c.norm(w) for w in part]
            heard = "".join(plain)
            if len(part) < n or len(heard) < 4 or not all(re.search(r"[^\W\d_]", w) for w in part):
                continue
            if any(w[-1:] in ".!?,;:" for w in part[:-1]) or re.search(r"[/@_\d]|\w[.-]\w", " ".join(part)):
                continue  # as in the clean-up: not across a pause, and never in a path, an address or a number
            if any(spelt in heard for _name, spelt, _sounds, _taught in listed):
                continue
            strange = [w.strip(".,!?;:…'\"’‘“”()") for w, p in zip(part, plain) if not c.known(p)]
            if any(len(w) > 1 and w.isupper() for w in strange):
                continue  # GPL, LLM: said letter by letter, and written as meant
            everyday, sounds = not strange, c.sound(heard)
            start = spots[i].start() + len(re.match(r"\W*", part[0]).group())
            end = spots[i + n - 1].end() - len(re.search(r"(?:['’]s)?\W*$", part[-1]).group())
            shown = " ".join(text[start:end].split())
            for name, spelt, name_sounds, taught in listed:
                if any(no == name.lower() and f" {said} " in f" {shown.lower()} " for said, no in refused):
                    continue  # nor with a word more: "cloud code did" would take the "did" along
                score = (ratio(spelt, heard) + ratio(name_sounds, sounds)) / 2
                if heard in taught:
                    score = 2 + n  # the person said so before, and the sentence did not settle it
                elif everyday and not (sounds == name_sounds and len(sounds) >= (ALONE if n == 1 else SOUND) and ratio(spelt, heard) >= .6):
                    continue
                elif not everyday and not (score >= (UNUSUAL if n == 1 else STRETCH) and sounds[:1] == name_sounds[:1] and len(name_sounds) >= 3):
                    continue
                if score > best[0]:
                    best = (score, (start, end, name))
    return best[1]


def offers(said, names, refused, most=3):
    """{id: (start, end, the name)} for the newest first, each question once. said: [(id, text)]."""
    out, refused = {}, set(refused)
    for key, text in said:
        found = guess(text, names, refused)
        if found:
            out[key] = found
            start, end, name = found
            refused.add((" ".join(text[start:end].lower().split()), name.lower()))
            if len(out) == most:
                break
    return out
