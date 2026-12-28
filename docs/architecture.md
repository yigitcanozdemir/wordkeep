# How the parts fit together

```mermaid
flowchart TD
    key([Your shortcut]) --> rec[Voxtype records]
    rec --> speech[Speech model<br>on this computer, or online by choice]
    speech -- what you said --> rules[Rules<br>stutters and taught names]
    names[(Your names<br>terms.txt)] --> rules
    rules --> model[Language model suggests]
    model --> check[merge checks every word]
    check -- your words, tidied --> paste[Voxtype pastes and saves]
    paste --> field([The app you were typing in])
    paste -- history --> app[The window<br>app/]
    rec -- voice level --> bar[The bar<br>overlay/]
    classDef ours fill:#FFD61F,stroke:#1C1600,color:#1C1600
    class rules,check,app,bar,names ours
```

Yellow is Wordkeep, the rest is Voxtype and the models. The rules and the check live in `cleanup/cleanup.py`.

If anything in the clean-up fails, what you said goes on unchanged.

| Part | What it does |
|---|---|
| `app/wordkeep.py` | The window: History, Names, Settings |
| `app/store.py` | Reads and changes everything on disk. With `models.py`, the only place where the app talks to Voxtype |
| `app/models.py` | Models and online services: what there is, what fits this computer, switching safely |
| `app/models_page.py`, `app/parts.py` | The Models page, and the small builders every page uses |
| `app/draw.py`, `app/logos.py` | Icons, company logos, the graphics card, tabs, the live voice line, the strip of a day |
| `overlay/` | The bar over other apps. A GNOME Shell extension, because GNOME gives ordinary windows no way to stay on top without being managed like a window |
| `cleanup/cleanup.py` | Voxtype runs it on every dictation: text in, text out |
| `app/learn.py`, `app/read_page.py` | Names read aloud: records a sentence, asks the speech model what it hears, deletes the recording, keeps the words it wrote for the name |
| `app/welcome_page.py` | The first start, shown until the settings exist |
| `app/languages.py`, `app/languages_page.py` | The two languages at hand and their models. The second is a Voxtype profile |
| `app/swap.py` | What the swap shortcut runs |
| `app/tidy.py` | The clean-up models Wordkeep runs itself, with llama.cpp in the service `wordkeep-tidy` |
| `app/mic_test.py` | Trying the microphone in Settings |
| `app/keep.py`, `app/sounds.py` | Voxtype runs `keep.py` when a recording starts. It makes a second recording and keeps it for a week |
| `app/guess.py` | "Did you mean…?" in History: words that may be a listed name |
| `app/again.py` | Listening to a dictation, and writing it again with another model |
| `app/place.py` | Where the models are kept, and moving them to another disk |
| `app/words.py`, `app/words/` | The app's own texts in other languages, one file each |
| `app/start.py` | The first start on a new computer. It adds what is missing and overwrites nothing |
| `packaging/` | The Ubuntu and Debian package: the app, the clean-up, the bar, the font and a tested Voxtype, all in `/usr/lib/wordkeep` and the system's usual places |
| `scripts/` | `check.sh` runs every check, `shots.sh` takes pictures in a hidden desktop, `engine.py` tests a Voxtype version, `logo.py` draws the logo and the picture in the README |

## Voxtype is the engine, unchanged

Wordkeep uses released versions of Voxtype through its commands, settings and files. It carries no changes of its own to Voxtype. An engine bug is reported or fixed there. This keeps Wordkeep small, and lets another engine take its place one day.

A new Voxtype version is supported after it has been tested with Wordkeep. Today that is 1.4.3.

## Installed from the package

The engine is in `/usr/lib/wordkeep/engine` and runs as `wordkeep-engine.service`. Its files are pinned by checksum in `packaging/engine.sha256`. Someone who already has a `voxtype.service` keeps it: the app then uses that one, because two engines would fight over the settings and the microphone.

Pasting means pressing Ctrl+V for the person, and Linux guards that. A udev rule lets whoever is logged in at the screen do it, so nobody has to join the `input` group. The price: any program that person runs could press keys too.

## Switching models

`models.py` never edits the real settings first. It changes a copy, and for an online service it sends one short hum through that copy, the way a real dictation would go. Only when that works is the copy put in place and the engine restarted. If the engine does not come up, the old settings go back.

Voxtype has its own key test (`voxtype keys check`). We do not use it, because in 1.4.3 it calls a wrong address for Groq, OpenAI, Mistral and Together AI and reports a good key as broken.

Some services stream live or rewrite text by default. Live streaming skips our clean-up, and rewriting breaks our promise, so `ONLINE` in `models.py` turns both off.

## A new Voxtype version

1. Run `scripts/engine.py path/to/new/voxtype`. All checks must pass.
2. Paste into a few apps by hand. No script covers that.
3. Raise the supported version here, in the README and in the changelog.

If something fails, report it to Voxtype and stay on the old version.

## The clean-up

The language model only makes a suggestion. `merge()` lines it up with what was said and allows three kinds of change: a dropped filler or stutter, punctuation and capitals, and a listed name that sounds like what was heard. An everyday English word becomes a name only if the person taught it.

Before that, `near_misses()` compares unusual words with the names by sound, and `where_it_fits()` asks the model whether everyday words mean the name in this sentence (ADR-0005). A line of `terms.txt` is `Postgres: a database = post gress, post grass?`. The question mark means "only where it fits".

## Where things are kept

| What | Where |
|---|---|
| Names | `~/.config/voxtype/terms.txt` |
| Keys for online services | `~/.config/voxtype/keys/`, readable only by the person |
| Settings | `~/.config/voxtype/config.toml`, and `app.json` for the look |
| History | `~/.local/share/voxtype/history/`, one file a day |
