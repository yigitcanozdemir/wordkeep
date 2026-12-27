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
3. **It stays on the computer.** No voice, text or names are sent anywhere, and there is no tracking.
4. **It stays light.** No Electron, and nothing busy while the app is idle.
5. **Voxtype stays unchanged.** Engine fixes go to Voxtype. See [docs/architecture.md](docs/architecture.md).

## Run it and test it

```sh
python3 app/wordkeep.py
python3 -m unittest discover -s tests
```

The tests use a throwaway home folder and need no model. Some need the word list at `/usr/share/dict/words` (`wamerican` on Ubuntu).

A change to the clean-up needs a test with the sentence that went wrong. A change to the interface needs a screenshot in both looks, with made-up text, and a check in a narrow window.

## Code

- Python with the standard library and PyGObject. Please ask before adding a dependency.
- Reading and changing files or settings belongs in `app/store.py`. Drawing belongs in `app/draw.py`.
- Comments say why, not what.
- Words in the app are short and plain. Colours, type and shapes follow [docs/brand.md](docs/brand.md).

## Commits and pull requests

- Branch from `main`: `feat/model-picker`, `fix/paste-on-kde`.
- [Conventional Commits](https://www.conventionalcommits.org): `feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`. The body says why.
- One change per pull request.

By contributing, you agree that your work is released under the [MIT licence](LICENSE). Please follow the [code of conduct](CODE_OF_CONDUCT.md).
