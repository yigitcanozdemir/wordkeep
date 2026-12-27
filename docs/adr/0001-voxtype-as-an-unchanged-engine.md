# ADR-0001: Voxtype is the engine, and we do not fork it

- **Status:** Accepted
- **Date:** 2026-12-27

## The question

Wordkeep needs recording, speech recognition and pasting. Voxtype does all three well, but its interface goes another way.

## What we decided

Wordkeep is its own project. It uses released versions of Voxtype unchanged, through commands, settings and files, and supports one tested version at a time.

## What else we looked at

- **A fork.** Voxtype releases often, sometimes several times a week. Merging would take more time than building Wordkeep.
- **Our interface inside Voxtype.** It would replace much of theirs, which is a lot to ask of a project with its own direction.
- **Building on [transcribe.cpp](https://github.com/handy-computer/transcribe.cpp) directly.** We would have to write recording, pasting and model downloads ourselves. It stays the way out if Voxtype stops.

## What follows from it

- Engine fixes go to Voxtype first. We wait on the last good version until they are released.
- The app talks to Voxtype only in `app/store.py` and `app/models.py`, so the engine can be replaced.
- A new engine version is offered to people only after it passes our tests.
