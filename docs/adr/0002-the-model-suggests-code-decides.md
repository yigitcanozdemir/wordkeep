# ADR-0002: The language model suggests, code decides

- **Status:** Accepted
- **Date:** 2026-12-27

## The question

A small language model is good at removing "um" and spotting misheard names. It also rewords, shortens and sometimes answers the text.

## What we decided

The model's answer is only a suggestion. Code lines it up with what was said, word by word, and accepts a dropped filler or stutter, punctuation, and a listed name that sounds like what was heard. Everything else goes back to the original words.

## What else we looked at

- **A stricter prompt.** It helps, but it promises nothing.
- **A bigger model.** Slower, heavier, and it still rewords.
- **Rules only, with no model.** Safe and fast, but it misses names nobody has taught it yet. It is the plan for computers without a graphics card.

## What follows from it

- A weaker model makes the clean-up less useful, never harmful, so people can choose their own.
- An everyday word becomes a name only when the person taught it.
