# Roadmap

In order. Tick an item in the pull request that finishes it.

- [ ] **Models.** The sidebar shows the speech model and what it runs on. A Models page downloads and switches them, and suggests one for this computer.
- [ ] **Updates.** A quiet "Update" in the sidebar when a tested engine version is out. One click downloads, checks, switches and goes back on failure.
- [ ] **Listen again.** Keep recordings as Opus for 7 days and at most 500 MB, oldest deleted first, easy to turn off.
- [ ] **First start and names.** See below.
- [ ] **Clean-up without Ollama.** Choose the model, or rules only on a computer without a graphics card.
- [ ] **A package for Ubuntu**, then Fedora and Arch.
- [ ] **An overlay for KDE and Hyprland**, then macOS.
- [ ] **Clean-up in languages other than English.**

## First start and names

Everybody's names are different, so the list starts empty and must fill itself with little work.

1. **First start asks one thing:** "Which names do you say often?" People, companies, products. Three are enough, and it can be skipped. Ready-made sets, such as programming, can be added with one tap.
2. **Say it, do not spell it.** Wordkeep shows each name in two short sentences and the person reads them aloud. The speech model they really use hears their own accent, and whatever it writes wrong is saved as "heard as". A microphone button beside every name does the same later.
3. **Teach while using it.** Select a wrong word in History and type the right one. This works today.
4. **Offer, never decide.** When the same unknown word keeps coming back, the Names page asks: "You said *Grogbot* four times. Is it a name?" One tap adds or dismisses it.

An everyday word on its own ("cloud") is never saved as "heard as" without asking, because it would change normal sentences.

**Where a language model helps, and where it does not.** We asked a small local model (`qwen3.5:4b`) to guess how 8 names would be misheard. It found 2 of the 17 mishearings we had seen or listed, so guesses are not used to fill the list. It stays useful for spotting a listed name in a sentence, which the clean-up already does with the check in ADR-0002.
