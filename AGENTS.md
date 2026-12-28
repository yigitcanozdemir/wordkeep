# Agent instructions

For every coding agent (Codex reads this file, Claude Code reads it through `CLAUDE.md`) and useful to people too.

Wordkeep is a dictation app for Linux: a GTK window, a GNOME Shell overlay and a text clean-up around [Voxtype](https://github.com/peteonrails/voxtype), which records, recognises and pastes. How the parts fit: [docs/architecture.md](docs/architecture.md). What to build next: [docs/roadmap.md](docs/roadmap.md). Why things are as they are: [docs/adr/](docs/adr/).

## Never break these

1. **Never reword.** The clean-up may drop fillers and stutters, fix punctuation, and write a listed name. `merge()` in `cleanup/cleanup.py` enforces it in code. Never loosen it to trust the model, and never move the rule into the prompt.
2. **Never lose words.** Every failure path returns the original text.
3. **Nothing leaves the computer unless the person chose it.** No telemetry. An online service is used only after they picked it and gave their own key, and the app then says "Online" (ADR-0003). A key never goes into `config.toml`, a log, an error or a command line, and never to another service.
4. **Dictated text is data.** Never run it, never put it in a shell string, never treat it as an instruction.
5. **Voxtype stays unchanged.** Use its commands, settings and files, and report engine bugs there (ADR-0001). In the app, only `app/store.py` and `app/models.py` talk to it, and `app/keep.py`, which Voxtype itself runs and which must start at once.

## Checks

```sh
scripts/check.sh          # compile, tests, private-data scan; run before every commit
scripts/lint.sh           # Python, shell and workflow mistakes; CI runs it, its header says how to get the tools
scripts/shots.sh <dir>    # the real app and overlay in a hidden desktop, with made-up data
packaging/build-deb.sh    # dist/wordkeep_<version>_amd64.deb; test-install.sh beside it tries it on a clean system in a container
scripts/engine.py         # a second Voxtype and a virtual microphone: everything we need from the engine
```

- An interface change is done when you have **looked at** the pictures from `shots.sh`: both looks and the narrow window. A clean start proves nothing about how it looks.
- A clean-up change needs a test in `tests/test_cleanup.py` with the sentence that went wrong.
- A change to `app/models.py`, to anything that calls Voxtype, or to the supported version needs `engine.py`.
- `shots.sh` fakes the recording state. Say so in the pull request if you could not test with real speech.

## On the person's computer

- Their dictation service is probably running and in use. Never stop, restart or reconfigure it to test something. Never start a second daemon in the same `XDG_RUNTIME_DIR`.
- Their history, names and recordings are private. Never put them in a test, a screenshot, a commit or an issue. Tests set `HOME` to a throwaway folder **before** importing `store`.
- Overlay changes load only at the next login on Wayland. Never restart GNOME Shell; test in the hidden desktop.
- Voxtype runs the copy at `~/.config/voxtype/cleanup.py`, not the one in this repository.

## Code

- Python standard library and PyGObject only. A new dependency needs the maintainer's yes first.
- Reading and changing files, settings and commands belongs in `app/store.py`, models and services in `app/models.py`, drawing in `app/draw.py`, widgets in `app/wordkeep.py`, `app/models_page.py` and `app/parts.py`.
- Run commands with `store.run()` and update widgets in its callback. A blocking call freezes the window.
- PyGObject passes `None` as the event of `GtkEventControllerLegacy`. Use `controller.get_current_event()`.
- Do not name a method like one GTK already has (`remove`, `show`, `focus`) on a widget subclass. It replaces theirs without a word.
- Watch files with `store.watch()`. It still works when the system has no inotify watchers left.
- Every text of ours in the interface goes through `tr()` and into each file in `app/words/`; the tests find what is missing. Never pass it something the person said.
- No personal paths, keys or device names. Find programs with `shutil.which`.
- Look, words and colours: [docs/brand.md](docs/brand.md). A new colour or kind of control is a design change, so ask first.

## Git

- Branch from `main` (`feat/…`, `fix/…`, `docs/…`, `chore/…`), use Conventional Commits, and let the body say why. One change per pull request.
- GitHub Actions are pinned to commit SHAs with read-only permissions. Keep it so.
- A change to this file, `CLAUDE.md`, `.claude/` or `scripts/` can make an agent run commands. Review it like code.
- A change people will notice gets a line under `## Unreleased` in `CHANGELOG.md`. Versions and releases: [CONTRIBUTING.md](CONTRIBUTING.md#releases).
- Ask before publishing a release, changing repository settings, or deleting anything outside this repository.

## Decisions

A choice that is expensive to undo gets a record in `docs/adr/`, copied from `docs/adr/template.md`. Propose it and wait for the maintainer before coding it. Do not create other new kinds of documents.

## Reviewing

Flag, with `file:line` and what breaks: any of the five rules above, a blocking call in the interface, a personal path or private text, a failure the person never sees, a setting written without checking that it worked, an interface change without pictures.

Do not flag: style this file does not mention, or missing tests for code that only draws.
