# Contributing to Wordkeep

Thank you for helping. Small, clear changes are the easiest to accept.

## Before you start

- **A bug:** open an issue with what you did, what happened and what you expected.
- **A new feature or a new look:** open an issue first, so nobody builds something that does not fit.
- **A bug in the speech engine:** if it also happens with Voxtype alone, please report it to [Voxtype](https://github.com/peteonrails/voxtype/issues).

Never post private dictations, recordings or your names list. Make up an example that shows the same problem.

## What Wordkeep promises

A change that breaks one of these will not be merged:

1. **It never rewords people.** The clean-up may drop fillers and stutters, fix punctuation and fix listed names. Nothing else.
2. **Words are never lost.** When something fails, the person gets the original text.
3. **It stays on the computer unless the person chooses otherwise.** An online service is used only after they pick it and give their own key. There is no tracking.
4. **It stays light.** No Electron, and nothing busy while the app is idle.
5. **Voxtype stays unchanged.** Engine fixes go to Voxtype. See [docs/architecture.md](docs/architecture.md).

## Run it and test it

```sh
python3 app/wordkeep.py       # the app, with your own history
scripts/check.sh              # everything that must pass
scripts/lint.sh               # looks for mistakes; the file says how to get its tools
scripts/shots.sh /tmp/shots   # pictures of every page, in a hidden desktop with made-up data
```

The app needs GNOME 50, Python 3.12, GTK 4.16, libadwaita 1.7 and [Voxtype](https://github.com/peteonrails/voxtype#readme) 1.4.3 with a speech model, running as a user service. The easiest way to get all of it is to install the package once. Two parts are copied by hand when you change them:

```sh
cp cleanup/cleanup.py ~/.config/voxtype/     # the clean-up that Voxtype runs
cp -r overlay/. ~/.local/share/gnome-shell/extensions/wordkeep@wordkeep.local/     # the bar, from your next login
```

The tests use a throwaway home folder and need no model. Some need the word list at `/usr/share/dict/words` (`wamerican` on Ubuntu).

A change to the clean-up needs a test with the sentence that went wrong. A change to the interface needs pictures from `scripts/shots.sh`.

## Code

- Python with the standard library and PyGObject. Please ask before adding a dependency.
- Reading and changing files or settings belongs in `app/store.py`, and models and services in `app/models.py`. Drawing belongs in `app/draw.py`.
- Comments say why, not what.
- Words in the app are short and plain. Colours, type and shapes follow [docs/brand.md](docs/brand.md).

## Working with a coding agent

Welcome, and [AGENTS.md](AGENTS.md) is written for it. Codex, Claude Code and most others find it by themselves. You are the author of what you send: read it, run it, and be able to explain it.

Big or costly decisions get a short record in [docs/adr/](docs/adr/) before the code.

## Commits and pull requests

- Branch from `main`: `feat/model-picker`, `fix/paste-on-kde`.
- [Conventional Commits](https://www.conventionalcommits.org): `feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`. The body says why.
- One change per pull request.
- A change people will notice gets a line under `## Unreleased` at the top of `CHANGELOG.md`. Add that heading if it is not there.
- `main` takes changes only through a pull request with green checks, so it can be released at any time.

## Releases

For the maintainer. Numbers follow [Semantic Versioning](https://semver.org). A published version never changes: a mistake gets a new number.

| | Version | Who gets it |
|---|---|---|
| Early | `0.2.0-beta.1`, then `-beta.2` | People who pick it on the releases page |
| Stable | `0.2.0` | Everybody who opens the newest release |

1. In a branch: `packaging/new-version.sh 0.2.0-beta.1`. It writes the number and date everywhere. Merge it like any change.
2. On a computer with a model: `scripts/engine.py`, if anything that talks to Voxtype changed.
3. On `main`: `git tag -a v0.2.0-beta.1 -m "Wordkeep 0.2.0-beta.1" && git push origin v0.2.0-beta.1`. GitHub builds the package, and installs it on clean systems.
4. `packaging/draft-release.sh v0.2.0-beta.1` makes a draft from that package. For a stable version it also signs the list that installed apps update from, so it asks for the password of the signing key. Read it on GitHub, then publish it. From then on GitHub locks the files and the tag, and signs them.
5. When people have used the early version without trouble, do the same with `0.2.0`. The script puts the notes of its early versions together, so read them once.

**An urgent fix** is a normal pull request and then the next small number, such as `0.2.1`. If `main` already holds unfinished work for the next version, make a branch `release/0.2` from the tag `v0.2.0`, merge the fix there, tag it there, and bring the fix to `main` too.

By contributing, you agree that your work is released under the [MIT licence](LICENSE). Please follow the [code of conduct](CODE_OF_CONDUCT.md).
