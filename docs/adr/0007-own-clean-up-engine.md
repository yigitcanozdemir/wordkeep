# ADR-0007: Wordkeep runs its own clean-up model

- **Status:** Accepted
- **Date:** 2026-12-27

## The question

The clean-up needed Ollama or an online service. Whoever had neither got simple rules, which know nothing about meaning, so everyday words could not be told from names (ADR-0005).

## What we decided

- Wordkeep downloads llama.cpp (MIT, 29 MB) and a model when the person picks one, as it does for speech. Both are pinned to one version and checked against a SHA-256 before use.
- It runs as the user service `wordkeep-tidy` and listens on a socket in a private folder, never on a network port. It may not open network connections at all.
- A model is offered only after it was measured in English and Turkish with the clean-up as it is: does it keep the words, and can it tell a name from an everyday word.
- Ollama and the online services stay as choices. `merge()` checks every answer, whatever wrote it.

## What else we looked at

- **Requiring Ollama.** A second program to install, with its own service, models and updates.
- **llama.cpp from Ubuntu.** Ubuntu 26.04 has it, but other systems have other versions or none, and new models need a new version.
- **Putting it in the package.** 75 MB unpacked for everybody, also for those who stay with rules.

## What follows from it

- Updating the engine means a new version and checksum in `app/tidy.py`, tried with every model on offer.
- The model stays in memory while it is chosen, as with Ollama. Choosing something else stops the service.
