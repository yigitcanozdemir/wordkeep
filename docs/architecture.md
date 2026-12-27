# How the parts fit together

```text
 shortcut ──► Voxtype (records, turns voice into text)
                 │ text
                 ▼
          cleanup/cleanup.py ◄── terms.txt (your names)
                 │ tidied text
                 ▼
          Voxtype pastes it and saves it to history
                 │ state, voice level, history files
        ┌────────┴────────┐
        ▼                 ▼
   overlay/ (bar)     app/ (window)
```

| Part | What it does |
|---|---|
| `app/wordkeep.py` | The window: History, Names, Settings |
| `app/store.py` | Reads and changes everything on disk. The only place where the app talks to Voxtype |
| `app/draw.py` | Icons, the live voice line, the strip of a day |
| `overlay/` | The bar over other apps. A GNOME Shell extension, because GNOME gives ordinary windows no way to stay on top without being managed like a window |
| `cleanup/cleanup.py` | Voxtype runs it on every dictation: text in, text out |
| `scripts/` | `check.sh` runs every check, `shots.sh` takes pictures in a hidden desktop |

## Voxtype is the engine, unchanged

Wordkeep uses released versions of Voxtype through its commands, settings and files. It carries no changes of its own to Voxtype. An engine bug is reported or fixed there. This keeps Wordkeep small, and lets another engine take its place one day.

A new Voxtype version is supported after it has been tested with Wordkeep. Today that is 1.4.3.

## The clean-up

The language model only makes a suggestion. `merge()` lines it up with what was said and allows three kinds of change: a dropped filler or stutter, punctuation and capitals, and a listed name that sounds like what was heard. An everyday English word becomes a name only if the person taught it.

## Where things are kept

| What | Where |
|---|---|
| Names | `~/.config/voxtype/terms.txt` |
| Settings | `~/.config/voxtype/config.toml`, and `app.json` for the look |
| History | `~/.local/share/voxtype/history/`, one file a day |
