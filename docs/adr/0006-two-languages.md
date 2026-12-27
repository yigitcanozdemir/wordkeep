# ADR-0006: Two languages, one key to talk and one to swap

- **Status:** Accepted
- **Date:** 2026-12-27

## The question

Many people dictate in more than one language. No local model we offer is the best in all of them, some do not know a language at all (Cohere 2.0 writes nonsense for Turkish), and what Wordkeep learns about a voice in one language is wrong in another.

## What we decided

- One shortcut talks. A second one, chosen by the person, swaps between two languages. Other languages are picked in the app.
- Each language has its own model, and only models that speak it can be chosen for it.
- The first language is the engine's plain setup. The second is a Voxtype profile named `wordkeep-<code>`, so the engine keeps both ready and stays unchanged (ADR-0001).
- Names are shared. The ways they are misheard belong to one language: English in `terms.txt`, others in `terms.<code>.txt`.
- The clean-up is told the language. Rules that rest on English words (names by sound, stutters, "um") run only for English. In other languages a name is written only for words the person taught, and words said twice stay, because in Turkish "yavaş yavaş" is meant.

## What else we looked at

- **A shortcut for each language.** One more thing to remember for every dictation.
- **Letting the model find the language.** It works with Qwen3-ASR, but it would force one model on both languages.

## What follows from it

- English words inside another language are a separate problem. A word list helps Qwen3-ASR, but the engine does not pass one to it yet.
- Swapping waits while a dictation is running.
- For the second language only models on this computer can be chosen for now.
