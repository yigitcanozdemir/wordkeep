# ADR-0003: Online services, only by choice

- **Status:** Accepted
- **Date:** 2026-12-27

## The question

A good speech model needs a graphics card or a strong processor. Many people have neither. Online services are fast on any computer, but the voice leaves it.

## What we decided

Wordkeep works on the computer by default and never suggests an online service. A person can pick one and give their own key. The app then says "Online" in the sidebar at all times. The same holds for the clean-up model.

## What else we looked at

- **Local only.** Simple to promise, but it leaves out people with old computers.
- **Our own server.** It costs money, needs accounts, and makes us the keeper of people's voices.
- **Falling back to an online service when the computer is slow.** Nobody should find out afterwards that their voice was sent away.

## What follows from it

- Services that rewrite text or stream live are set not to. See `ONLINE` in `app/models.py`.
- A key is stored once, readable only by its owner, and is used for that service alone.
- A person's own server needs https, unless it is in their own network.
