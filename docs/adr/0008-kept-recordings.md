# ADR-0008: Recordings are kept for a week

- **Status:** Accepted
- **Date:** 2026-12-27

## The question

When a dictation comes out wrong, nobody can tell why. Was it the microphone, the model, or the way it was said? Voxtype deletes a recording as soon as it is written, so there is nothing to listen to and nothing to try another model on.

## What we decided

- Wordkeep keeps the sound of each dictation for 7 days, at most 500 MB, the oldest going first. It is on from the start, because the recording is missed only after something went wrong. A switch in Settings turns it off and deletes what is there.
- It stays on the computer, in a folder only the person can read. Writing it again uses models on this computer only, and no online service tidies the result.
- Voxtype runs `app/keep.py` when a recording starts. That makes a second recording from the same microphone, as FLAC, because Voxtype has no setting that keeps its own. It is made at 48 kHz: a model needs only 16, but a person who listens then hears a dull voice and blames the microphone. 500 MB hold about 4 hours of speech.
- A recording stays only if its dictation arrives in the history. So nothing is kept that was cancelled, that was said into a password manager, or that was made while saving is off. Deleting a dictation deletes its sound, and a sound whose dictation has left the history goes at the next clean-up.

## What else we looked at

- **Off from the start.** More private, but then the recording is missing when somebody wants to know what went wrong.
- **Waiting for Voxtype to do it.** Cleaner, because one recording is enough. We will offer it there and drop ours when it exists.
- **Opus.** A third of the size, but it needs another program. FLAC needs only what is already installed, and loses nothing.
- **Letting the window or the bar record.** The window is mostly closed, and the bar exists only on GNOME.

## What follows from it

- The second recording starts a moment later, so the very first sound can be missing in it.
- Somebody who already uses `output.pre_recording_command` in Voxtype keeps their command, and has no recordings here.
- `keep.py` reads Voxtype's settings, state and history itself. Loading the app's own code for that would take too long at the start of a recording.
- Somebody whose Voxtype uses a device by its ALSA name (`audio.device`) has no recordings here: we could not be sure to open the same microphone.
- When it is not clear which dictation a recording belongs to, it is deleted.
- Files are cleaned up at each dictation, when the app opens and when the packaged engine starts. While none of these happens, they stay longer than 7 days.
