"""The app's own words in the person's language. English is in the code; every other language is one file in words/."""
import json
import os
from pathlib import Path

from gi.repository import GLib

import store

FOLDER = Path(__file__).with_name("words")
LANGUAGES = {"en": "English", "tr": "Türkçe"}  # each in its own language, so that everybody finds theirs
_said = {}
_computer = (GLib.get_language_names() or [""])[0].split("_")[0]  # read once, because load() changes what GLib answers


def chosen():
    """What the person picked, or None to follow the computer."""
    code = store.prefs().get("words")
    return code if code in LANGUAGES else None


def computer():
    """The language of the computer, also when the app has no texts in it."""
    return _computer


def language():
    return chosen() or (_computer if _computer in LANGUAGES else "en")


def load():
    code = language()
    _said.clear()
    if code != "en":
        _said.update(json.loads((FOLDER / f"{code}.json").read_text(encoding="utf-8")))
    os.environ["LANGUAGE"] = code  # for the few words GTK brings itself


def tr(text, **parts):
    """The text in the language of the app. Only for our own words, never for something the person said.
    What follows || is a note for translators, where one English word has two meanings."""
    text = _said.get(text) or text.split("||")[0]
    return text.format(**parts) if parts else text


def number(n):
    return f"{n:,}".replace(",", tr(","))


def count(n, one):
    """'4 dictations'. Languages without a plural after a number have the same word for both."""
    return f"{number(n)} {tr(one if n == 1 else one + 's')}"


def order(text):
    """For sorting: Ç comes after C and İ after I, not after Z."""
    if language() != "tr":
        return text.lower()
    for a, b in ("çc", "ğg", "ıh", "öo", "şs", "üu"):
        text = text.replace(a.upper() if a != "ı" else "I", a).replace(a, b + "~")
    return text.replace("İ", "i").lower()


load()
