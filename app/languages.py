"""The languages a person dictates in: up to two at hand, one of them on, each with its own model."""
import models
import store
import tidy
from words import tr

# code: (English name, its own name)
NAMES = {
    "ar": ("Arabic", "العربية"), "bg": ("Bulgarian", "Български"), "cs": ("Czech", "Čeština"), "da": ("Danish", "Dansk"),
    "de": ("German", "Deutsch"), "el": ("Greek", "Ελληνικά"), "en": ("English", "English"), "es": ("Spanish", "Español"),
    "et": ("Estonian", "Eesti"), "fa": ("Persian", "فارسی"), "fi": ("Finnish", "Suomi"), "fr": ("French", "Français"),
    "hi": ("Hindi", "हिन्दी"), "hr": ("Croatian", "Hrvatski"), "hu": ("Hungarian", "Magyar"), "id": ("Indonesian", "Bahasa Indonesia"),
    "it": ("Italian", "Italiano"), "ja": ("Japanese", "日本語"), "ko": ("Korean", "한국어"), "lt": ("Lithuanian", "Lietuvių"),
    "lv": ("Latvian", "Latviešu"), "mk": ("Macedonian", "Македонски"), "ms": ("Malay", "Bahasa Melayu"), "nl": ("Dutch", "Nederlands"),
    "pl": ("Polish", "Polski"), "pt": ("Portuguese", "Português"), "ro": ("Romanian", "Română"), "ru": ("Russian", "Русский"),
    "sk": ("Slovak", "Slovenčina"), "sl": ("Slovenian", "Slovenščina"), "sv": ("Swedish", "Svenska"), "th": ("Thai", "ไทย"),
    "tr": ("Turkish", "Türkçe"), "uk": ("Ukrainian", "Українська"), "vi": ("Vietnamese", "Tiếng Việt"), "zh": ("Chinese", "中文"),
}


def name(code):
    return tr(NAMES.get(code, (code, code))[0])


def speakers(code):
    """The models on offer for a language."""
    return [m for m in models.LOCAL if code in m.speaks]


def best(code, pc):
    """The model to suggest: the usual one for this computer if it speaks the language, or the best that does."""
    usual = models.suggested(pc)
    fits = speakers(code)
    first = next((m for m in fits if m.name == usual), None)
    if first:
        return first
    strong, some = pc["vram"] >= 4 * 2**30, pc["vram"] >= 2 * 2**30
    if code == "tr" and some:  # fewer mistakes than Qwen3-ASR in recordings of a person, most of all when they talk fast
        return next(m for m in fits if m.name == "large-v3-turbo")
    order = ("gguf", "parakeet", "whisper") if some else ("parakeet", "whisper")
    # Of Qwen3-ASR the big one makes fewer mistakes; of the others the small one is quick enough for any computer.
    return next((m for engine in order for m in sorted(fits, key=lambda m: m.size, reverse=strong and engine == "gguf") if m.engine == engine), None)


def picks(codes, before, now, pc):
    """{code: model} for the languages chosen in Settings. before: (codes, {code: model}) as saved.
    A language that was at hand keeps its model. None is an online service or a model of the person's own, which stays only where it was."""
    old, saved = before
    if list(codes) == list(old):
        return dict(saved)
    return {code: saved.get(code) or (None if stays(code, codes, old) else now.get(code) or (pc and best(code, pc))) for code in codes if code}


def stays(code, codes, old):
    """Whether a language has the same place as before. The first one is the engine's plain setup, the second a profile."""
    return code in old and list(old).index(code) == list(codes).index(code)


def instead(code, m):
    """What to offer beside a download of m: the biggest model that is here already, else the smallest there is. None when that is m itself."""
    fits = speakers(code)
    other = max((x for x in fits if x.installed), key=lambda x: x.size, default=None) or min(fits, key=lambda x: x.size)
    return None if other is m else other


def model(code, c=None):
    """The model a language uses now, or None."""
    c = c if c is not None else store.config()
    if code == store.pair()[0]:
        kind, m = models.current(c)
        return m if kind == "local" else None
    p = c.get("profiles", {}).get(store.profile(code), {})
    return next((m for m in models.LOCAL if (m.engine, m.name) == (p.get("engine"), p.get("model"))), None)


def current(c=None, code=None):
    """Like models.current(), for the language that is on or another one at hand."""
    code = code or store.language()
    if code == store.pair()[0]:
        return models.current(c)
    m, o = model(code, c), service(code, c)
    return ("local", m) if m else ("online", o) if o else ("other", name(code))


def service(code, c=None):
    """The online service a language uses, or None."""
    c = c if c is not None else store.config()
    if code == store.pair()[0]:
        kind, o = models.current(c)
        return o if kind == "online" else None
    engine, whisper = c.get("profiles", {}).get(store.profile(code), {}).get("engine"), c.get("whisper", {})
    id = whisper.get("remote_provider") or "custom" if engine == "remote" else engine
    return next((o for o in models.ONLINE if o.id == id and models.shared(o) == (engine == "remote")), None)


def use_online(o, key, model, address, done, code):
    """An online service for one of the languages at hand."""
    models.use_online(o, key, model, address, done, lambda file: online_plan(o, model, address, code, file))


def online_plan(o, model, address, code, file):
    """(what to change, what to try), worked out when it is this change's turn: the languages can be others by then. Raises ValueError when it cannot be."""
    c, codes = store.config(), store.pair()
    if code not in codes:
        raise ValueError(tr("The settings changed meanwhile. Please try again"))
    whisper = c.get("whisper", {})
    for other in codes:
        theirs = service(other, c)
        if other != code and theirs and models.shared(theirs) and models.shared(o) and (theirs is not o or o.id == "custom" and address != whisper.get("remote_endpoint")):
            raise ValueError(tr("{service} does not work beside {other}, which your other language uses", service=tr(o.title), other=tr(theirs.title)))
    same = whisper.get("remote_provider") == o.id if o.preset else not whisper.get("remote_provider") and whisper.get("remote_endpoint") == address
    if models.shared(o) and whisper.get("remote_api_key") and not same:  # Voxtype would send it along
        raise ValueError(tr("Your Voxtype settings hold a key for another server. Remove whisper.remote_api_key there first"))
    if code == codes[0]:
        return models.online_changes(o, model, address, file, code), True
    first = service(codes[0], c)
    if models.shared(o) and not model:  # said outright, or it would quietly be the first language's, now or later
        model = o.model or (first is o and whisper.get("remote_model")) or ""
        if not model:
            raise ValueError(tr("Write the name of your server's model too"))
    command = cleanup(code) if tidies(code, c) else None
    # Said outright too, so the first language's Whisper stays on this computer.
    stay = [("whisper.mode", "local")] if models.shared(o) and "mode" not in whisper and "backend" not in whisper else []
    return stay + models.second_changes(o, model, address, file, code, first, command), models.online_changes(o, model, address, file, code)


def used(m):
    """Another language may need a model that this one does not use."""
    return any(model(code) is m for code in store.pair())


def use(m, done, code=None):
    """Another model for the language that is on, or for another one at hand."""
    codes, code = store.pair(), code or store.language()
    if len(codes) == 1:
        choose(codes[0], None, {codes[0]: m}, done)
    else:
        choose(*codes, {**{c: model(c) for c in codes}, code: m}, done)


def tidies(code=None, c=None):
    """Whether the clean-up is switched on for a language, usually the one that is on."""
    c, code = c if c is not None else store.config(), code or store.language()
    if code == store.pair()[0]:
        return bool(c.get("output", {}).get("post_process", {}).get("command"))
    return bool(c.get("profiles", {}).get(store.profile(code), {}).get("post_process_command"))


def online(c=None):
    """(the voice goes to a service, the text goes to one), for the language that is on."""
    return current(c)[0] == "online", tidies(c=c) and models.tidy()["kind"] == "online"


def tidy_now(c=None):
    """The clean-up is on, off, or None: another program tidies, which the person set up in Voxtype and which stays."""
    command = (c if c is not None else store.config()).get("output", {}).get("post_process", {}).get("command")
    return None if command and "cleanup.py" not in command else bool(command)


def tidying(on, done):
    """The clean-up on or off, in every language at hand."""
    first, *rest = store.pair()
    changes = [("output.post_process.command", cleanup(first) if on else None)]
    changes += [(f"profiles.{store.profile(code)}.post_process_command", cleanup(code) if on else None) for code in rest]
    models.background(lambda: models._apply(changes, False), done)


def cleanup(code):
    return store.CLEANUP if code == "en" else f"{store.CLEANUP} --language {code}"


def plain_changes(code, m, tidy):
    """The first language is the engine's own setup."""
    changes = [("engine", m.engine), (f"{m.engine}.model", m.name), ("text.language", code)]
    if tidy is not None:
        changes.append(("output.post_process.command", cleanup(code) if tidy else None))
    if m.engine != "parakeet":  # it finds the language by itself and has no setting for it
        changes.append((f"{m.engine}.language", code))
    return changes + ([("whisper.mode", "local")] if m.engine == "whisper" else []) + ([rest(m.engine)] if store.rests() else [])


def rest(engine):
    """The engine frees a model after each dictation, and loads it again while the person talks."""
    return f"{engine}.on_demand_loading", "true"


def note_rests(changes, c):
    """Remembers what an engine had before, so switching this off brings back what the person had chosen themselves."""
    had = dict(store.prefs().get("rested") or {})
    for key, _value in changes:
        engine, _, name = key.partition(".")
        if name == "on_demand_loading":
            had.setdefault(engine, c.get(engine, {}).get(name))
    store.set_pref("rested", had)


def second_rests(m, first, c):
    """The same for the second language. first: the engine of the first one. An engine without a model refuses the setting, so it gets one. Theirs stays."""
    return [*([] if m.engine == first or c.get(m.engine, {}).get("model") else [(f"{m.engine}.model", m.name)]), rest(m.engine)]


def free_memory(on, done):
    """Lets the models leave the memory while nobody dictates, or keeps them there. The old way comes back when one does not start with it."""
    def work():
        c, before = store.config(), store.CONFIG.read_text(encoding="utf-8")
        engine, second = c.get("engine", "whisper"), next(iter(store.pair()[1:]), None)
        changes = [] if models.current(c)[0] == "online" else [rest(engine)]
        if second and (m := model(second, c)):
            changes += second_rests(m, engine, c)
        changes = changes if on else [(f"{e}.on_demand_loading", None if had is None else str(had).lower()) for e, had in (store.prefs().get("rested") or {}).items()]
        ok, why = models._applied(changes, False) if changes else (True, "")
        if not ok:
            return ok, why
        now = models.tidy()
        own, was, noted, why = tidy.model(now.get("model")) if now["kind"] == "own" else None, store.rests(), store.prefs().get("rested") or {}, ""
        try:
            store.set_pref("free_memory", on)
            note_rests(changes, c) if on else store.set_pref("rested", {})
            if not own or tidy.start(own):
                if now["kind"] != "ollama" or not on or models.ollama_rests(now["model"]):
                    return True, ""
                why = tr("Ollama did not answer, so nothing was changed")
        except OSError as e:
            why = str(e)[:140]
        back = True
        for step in (lambda: store.set_pref("free_memory", was) or True, lambda: store.set_pref("rested", noted) or True, lambda: models.put_back(before), lambda: not own or tidy.start(own)):
            try:  # each one, also when another fails
                back = step() and back
            except OSError:
                back = False
        if not back:
            return False, tr("That did not work, and the old settings could not be put back. Please start Wordkeep again")
        return False, why or tr("{model} did not start on this computer", model=own.title)

    def alone():
        with models._one:
            return work()
    models.background(alone, done)


def profile_changes(code, m, tidy):
    p = f"profiles.{store.profile(code)}"
    return [(p, None), (f"{p}.engine", m.engine), (f"{p}.model", m.name), *([(f"{p}.post_process_command", cleanup(code))] if tidy else []),
            *([] if m.engine == "parakeet" else [(f"{p}.language", code)])]

def choose(first, second, chosen, done):
    """Puts one or two languages at hand. chosen: {code: Local}. The settings are tried first, and nothing changes when they fail."""
    old = store.pair()
    for code in filter(None, (first, second)):
        if not chosen.get(code):
            if stays(code, (first, second), old):
                continue  # an online service or a model of their own stays as it is
            done(False, tr("Choose a model for {language}", language=name(code)))
            return
        if code not in chosen[code].speaks:
            done(False, tr("{model} does not speak {language}", model=chosen[code].title, language=name(code)))
            return
    for code in filter(None, (first, second)):
        if chosen.get(code) and not chosen[code].installed:
            done(False, tr("{model} is not downloaded yet", model=chosen[code].title))
            return
    tidy = tidy_now()  # one switch for all languages, and it stays as the person left it
    changes = plain_changes(first, chosen[first], tidy) if chosen.get(first) else []
    changes += [(f"profiles.{store.profile(code)}", None) for code in old[1:] if code != second]
    if chosen.get(second):
        changes += profile_changes(second, chosen[second], tidy)
        if store.rests():
            c = store.config()
            changes += second_rests(chosen[second], chosen[first].engine if chosen.get(first) else c.get("engine", "whisper"), c)

    def work():
        before = store.CONFIG.read_text(encoding="utf-8")
        c = store.config()
        ok, message = models._apply(changes, False)
        if ok:
            if store.rests():
                try:
                    note_rests(changes, c)
                except OSError as e:
                    return False, str(e)[:140] if models.put_back(before) else tr("That did not work, and the old settings could not be put back. Please start Wordkeep again")
            now = store.language()
            if not store.set_languages([first] + ([second] if second else []), now if now in (first, second) else first):
                models.put_back(before)
                return False, tr("Your desktop did not accept the change of the shortcut")
        return ok, message

    def alone():
        with models._one:
            return work()
    models.background(alone, done)
