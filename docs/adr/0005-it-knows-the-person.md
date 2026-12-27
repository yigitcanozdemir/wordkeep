# ADR-0005: Wordkeep knows the person

- **Status:** Accepted
- **Date:** 2026-12-27

## The question

A speech model knows a language, not a person. It hears a name in somebody's own accent, writes the likeliest everyday words, and the sound is gone. How do names come out right without breaking the promise never to reword?

## What we decided

What Wordkeep knows about the person is its core: their names, how those come out in their voice, and what each name is. It stays on their computer and works with any speech model.

A name is written in place of what was heard only when:

1. **the words are unusual and sound like the name** ("hats nur" for Hetzner). They mean nothing else, so sound is enough.
2. **the words are everyday ones, the person taught them, and the sentence is about the name** ("restart post grass"). A language model answers three short questions about the meaning. All three must say yes. It never writes a word here, and any doubt or failure keeps what was said.

A person can still choose that everyday words always become a name.

## What else we looked at

We had synthetic voices with Indian, Korean, Chinese, Spanish, Arabic and Vietnamese accents read 256 sentences: half with a name, half with the everyday words it is mistaken for.

- **Always replace what was taught**, as before. 107 of 128 names came out right, and 27 of 128 ordinary sentences got a wrong word. The rule above: 97 and 3.
- **Give the names to the speech model.** From 42 to 49 of 80 with Qwen3-ASR and from 41 to 44 with Parakeet. Cohere takes no list. Worth adding later, not enough alone.
- **Ask a second speech model.** It also knows only the sound, so it agrees with the first on "cut him some slack".
- **One question about the meaning.** It put a name into 27 of 80 ordinary sentences.

## What follows from it

- The numbers come from synthetic voices, and the first 80 + 80 sentences were used while making the rule. Real people have to confirm them before we claim anything.
- Everyday words need a language model. With simple rules only, they stay as they were said, unless the person chose "always".
- Next: names read aloud at the first start, and an offer in History when Wordkeep is not sure.
