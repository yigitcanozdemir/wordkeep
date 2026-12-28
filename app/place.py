"""Where the models are kept. They are large, so they can live on another disk: the usual folders then point there."""
import filecmp
import os
import shutil
from pathlib import Path

import languages
import models
import store
import tidy
from words import tr

LINKS = {"speech": models.MODELS, "tidy": tidy.FILES}
NAME = "Wordkeep models"


def now():
    """(the folder of the speech models, bytes free there), or (that folder, None) when its disk is not connected."""
    real = Path(os.path.realpath(models.MODELS))
    at = real
    try:
        if models.MODELS.is_symlink() and not real.exists():
            return real, None
        while not at.exists():
            at = at.parent
        return real, shutil.disk_usage(at).free
    except OSError:  # a disk that does not answer
        return real, None


def short(path):
    """~/Models instead of the whole way there."""
    try:
        return "~/" + str(path.relative_to(store.HOME))
    except ValueError:
        return str(path)


def _files(folder):
    return [f.relative_to(folder) for f in folder.rglob("*") if f.is_file()] if folder.is_dir() else []


def _copy(old, new, tell):
    """On the same disk both names stand for one file. Elsewhere it is copied and written out before anything else happens."""
    new.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    half = new.with_name(new.name + ".moving")
    half.unlink(missing_ok=True)
    try:
        try:
            os.link(old, half)
            tell(old.stat().st_size)
        except OSError:
            with open(old, "rb") as a, open(half, "wb") as b:
                while block := a.read(1 << 22):
                    b.write(block)
                    tell(len(block))
                b.flush()
                os.fsync(b.fileno())
        if half.stat().st_size != old.stat().st_size:
            raise OSError(tr("The copy is not complete"))
        os.replace(half, new)
    except OSError:
        half.unlink(missing_ok=True)
        raise


def _point(link, to):
    """Makes the usual folder point to the new one. Returns how to undo it, and the real folder it put aside, if there was one."""
    link.parent.mkdir(parents=True, exist_ok=True)
    fresh = link.with_name(link.name + ".new")
    fresh.unlink(missing_ok=True)
    os.symlink(to, fresh)
    aside = None
    if link.is_symlink():
        before = os.readlink(link)

        def undo():
            fresh.unlink(missing_ok=True)
            os.symlink(before, fresh)
            os.replace(fresh, link)
    elif link.exists():
        aside = link.with_name(link.name + ".before")
        os.rename(link, aside)

        def undo():
            link.unlink(missing_ok=True)
            os.rename(aside, link)
    else:
        def undo():
            link.unlink(missing_ok=True)
    try:
        os.replace(fresh, link)
    except OSError:
        fresh.unlink(missing_ok=True)
        if aside:
            os.rename(aside, link)
        raise
    return undo, aside


def _clear(folder, files):
    """Only the files that were moved, and the folders this leaves empty."""
    for f in files:
        (folder / f).unlink(missing_ok=True)
    for d in sorted((d for d in folder.rglob("*") if d.is_dir()), reverse=True):
        if not any(d.iterdir()):
            d.rmdir()
    if folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()


def _works():
    """The engine and our clean-up model start from the new place. Before the first start there is nothing to try."""
    if store.OURS and not store.CONFIG.exists():
        return True
    if any(languages.current(code=code)[0] != "online" for code in store.pair()) and not models._restart():
        return False
    mine = tidy.model(models.tidy().get("model")) if models.tidy()["kind"] == "own" else None
    return not mine or tidy.start(mine)


def move(target, tell):
    """Copies everything, points there, tries it, and only then deletes the old files. Not for the interface thread."""
    models.moving = True  # nothing else may add or delete a model meanwhile
    try:
        with models._one:
            return _move(target, tell)
    finally:
        models.moving = False


def _move(target, tell):
    if store.state() not in ("idle", "off", "stopped"):
        return False, tr("Finish your dictation first")
    if models.Download.active:
        return False, tr("Wait until the download is finished")
    root = Path(os.path.realpath(target))
    root = root if root.name == NAME else root / NAME
    old = {part: Path(os.path.realpath(link)) for part, link in LINKS.items()}
    if any(link.is_symlink() and not old[part].exists() for part, link in LINKS.items()):
        return False, tr("The disk with your models is not connected")
    if any(p.is_symlink() for p in (root, *(root / part for part in LINKS))):
        return False, tr("Pick a folder outside the one they are in now")  # it could lead back to the same files
    todo = {part: folder for part, folder in old.items() if not ((root / part).exists() and folder.exists() and os.path.samefile(folder, root / part))}
    if not todo:
        return False, tr("They are there already")
    if any(root == folder or folder in root.parents for folder in todo.values()):
        return False, tr("Pick a folder outside the one they are in now")
    files = {part: _files(folder) for part, folder in todo.items()}
    whole = sum((todo[part] / f).stat().st_size for part, some in files.items() for f in some)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if any(folder.exists() and folder.stat().st_dev != root.stat().st_dev for folder in todo.values()) and shutil.disk_usage(root).free < whole + 5 * 10**8:
        return False, tr("There is not enough free space on the disk")
    done, made, undo, aside = 0, [], [], {}

    def more(n):
        nonlocal done
        done += n
        tell(done / max(whole, 1))
    try:
        for part, folder in todo.items():
            (root / part).mkdir(exist_ok=True, mode=0o700)
            for f in files[part]:
                if not (root / part / f).exists():
                    made.append((part, f))
                    _copy(folder / f, root / part / f, more)
                elif not filecmp.cmp(folder / f, root / part / f, shallow=False):
                    raise OSError(tr("There are other models in that folder already"))
        for part in todo:
            back, aside[part] = _point(LINKS[part], root / part)
            undo.append(back)
        if not _works():
            raise OSError(tr("The models did not start from there, so nothing was changed"))
    except OSError as e:
        for back in reversed(undo):
            back()
        for part in todo:
            _clear(root / part, [f for p, f in made if p == part])
        if not any(root.iterdir()):
            root.rmdir()
        if undo and not _works():
            return False, tr("The models did not start again. Log out and in again")
        return False, e.strerror or str(e)
    for part, folder in todo.items():
        left = aside[part] or folder  # without one put aside, the usual folder was a link already or did not exist
        if left.is_dir() and not left.is_symlink():
            _clear(left, files[part])
    return True, ""
