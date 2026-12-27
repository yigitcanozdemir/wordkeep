# Roadmap

In order. Tick an item in the pull request that finishes it.

- [x] **Models.** The sidebar shows the speech model and what it runs on. A Models page downloads and switches them, and suggests one for this computer. Ten online services work with a person's own key.
- [ ] **Updates.** A quiet "Update" in the sidebar when a tested engine version is out. One click downloads, checks, switches and goes back on failure.
- [ ] **Listen again.** Keep recordings as Opus for 7 days and at most 500 MB, oldest deleted first, easy to turn off. In History: play a dictation, and write it again with another model. Voxtype deletes a recording once it is written, so this needs a change there.
- [x] **First start and names.** See below. What is left is offering a name (point 4).
- [ ] **Offer a name when unsure.** History marks words that may be a name, and one click decides ([ADR-0005](adr/0005-it-knows-the-person.md)).
- [ ] **Try the names rule with real people.** So far only synthetic voices.
- [x] **Clean-up without Ollama.** Wordkeep downloads and runs a small model itself ([ADR-0007](adr/0007-own-clean-up-engine.md)).
- [ ] **Packages**, as in [ADR-0004](adr/0004-how-people-install-it.md): Ubuntu and Debian, then Arch and Fedora.
- [ ] **Try the suggestions on slow computers.** They are estimates until somebody measures them.
- [ ] **An overlay for KDE and Hyprland**, then macOS.
- [x] **Clean-up in languages other than English.** Measured in Turkish. What sounds alike is still only judged in English.
- [ ] **English words inside other languages.** The models here write 13 to 18 of 28 such words right. A list of words for each language helps, and needs a small change in Voxtype.

## First start and names

Everybody's names are different, so the list starts empty and must fill itself with little work.

1. **First start asks one thing:** "Which names do you say often?" People, companies, products. Three are enough, and it can be skipped. Ready-made sets, such as programming, can be added with one tap.
2. **Say it, do not spell it.** Wordkeep shows each name in three short sentences and the person reads them aloud. The speech model they really use hears their own accent, and whatever it writes wrong is saved as "heard as". A microphone button beside every name does the same later.
3. **Teach while using it.** Select a wrong word in History and type the right one. This works today.
4. **Offer, never decide.** When the same unknown word keeps coming back, the Names page asks: "You said *Grogbot* four times. Is it a name?" One tap adds or dismisses it.

An everyday word on its own ("cloud") is never saved as "heard as" without asking, because it would change normal sentences.

**Where a language model helps, and where it does not.** We asked a small local model (`qwen3.5:4b`) to guess how 8 names would be misheard. It found 2 of the 17 mishearings we had seen or listed, so guesses are not used to fill the list. It stays useful for spotting a listed name in a sentence, which the clean-up already does with the check in ADR-0002.
