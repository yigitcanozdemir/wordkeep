# ADR-0004: How people install it

- **Status:** Accepted
- **Date:** 2026-12-27

## The question

Wordkeep is an app, an engine that runs in the background, a desktop shortcut, a GNOME extension and a font. How does somebody who is not technical install all that, and keep it up to date?

## What we decided

1. **A `.deb` from our own package source**, for Ubuntu and Debian. Open the file, click Install. It adds the source, so updates arrive with the system's own.
2. **One command** for people who like the terminal. It finds the system and installs the same package.
3. **AUR** for Arch and **COPR** for Fedora, from the same files.

The package carries the tested Voxtype in its own folder, so it never clashes with a Voxtype somebody already has. Speech models are not in the package. The first start downloads the one that fits.

## What else we looked at

- **Flatpak and Snap.** Their sandbox is made to stop an app from typing into other apps, running a service and adding a desktop extension. That is most of what Wordkeep does.
- **AppImage.** One file, but nothing installs the service, the shortcut or the updates.
- **pip.** It needs a terminal and system libraries, and it cannot install the rest.

## What follows from it

- Inside a package, the system updates Wordkeep and the engine together. The app only says that an update is there.
- A release is built by GitHub Actions from a tag, after `check.sh`. The workflow may only read, so the maintainer makes the draft with `packaging/draft-release.sh` and publishes it. `engine.py` runs on a computer with a model before the tag.
- The package source is the newest stable release itself: `releases/latest/download` on GitHub always leads there, and the release carries the signed list (`packaging/apt-index.sh`). The list names the package at its own release, so an update still works when a newer one has just come out. No second place to keep, and no early version ever arrives by itself. The package brings the source from the first stable version on, because before that the address is empty.
- We need a signing key, kept outside the repository and outside GitHub. `packaging/wordkeep.asc` is its public half, and the maintainer's computer signs while making the draft. If the key is lost, people must install once by hand; if it is stolen, somebody could send them a false update. So it has a password and a copy in a safe place.
