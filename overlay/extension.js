// A small pill at the bottom of the screen while Voxtype listens or writes.
//
// Voxtype's own overlay needs layer-shell, which GNOME does not have, and an ordinary window
// would be tiled by Forge. This one belongs to the shell: no window, no focus taken.

import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const DIR = `${GLib.get_user_runtime_dir()}/voxtype`;
const PREFS = `${GLib.get_home_dir()}/.config/voxtype/app.json`;
// The packaged engine, unless the person has set up a Voxtype of their own. The same rule as packaged() in app/store.py.
const PACKAGE = '/usr/lib/wordkeep/engine';
const exists = path => GLib.file_test(path, GLib.FileTest.EXISTS);
const OURS = exists(`${PACKAGE}/voxtype`) &&
    ![`${GLib.get_home_dir()}/.config/systemd/user`, '/etc/systemd/user', '/usr/lib/systemd/user']
        .some(units => exists(`${units}/voxtype.service`));
const program = name => OURS ? `${PACKAGE}/${name}`
    : GLib.find_program_in_path(name) ?? `${GLib.get_home_dir()}/.local/bin/${name}`;
const VOXTYPE = program('voxtype');
const BRIDGE = program('voxtype-audio-bridge');
const BARS = 18;
const BAR_MAX = 26;
const FROM_BOTTOM = 72;
const EVERY = 50000;  // microseconds between two steps of the wave. The sound comes in a hundred times a second
const WORDS = {
    en: {
        no_speech: 'No speech heard', no_input: 'Microphone is silent', error: 'Transcription failed',
        output_failed: 'Could not paste', limit: 'Time limit reached', writing: 'Writing',
        cancel: 'Cancel', stop: 'Stop and paste',
    },
    tr: {
        no_speech: 'Ses duyulmadı', no_input: 'Mikrofondan ses gelmiyor', error: 'Yazıya dökülemedi',
        output_failed: 'Yapıştırılamadı', limit: 'Süre doldu', writing: 'Yazıyor',
        cancel: 'Vazgeç', stop: 'Bitir ve yapıştır',
    },
};

export default class DictationPill extends Extension {
    enable() {
        this._state = 'idle';
        this._levels = new Array(BARS).fill(0);
        this._build();
        // GLib keeps watching a path that does not exist yet, so a service restart is fine.
        // With no file watcher left on the system, look four times a second instead.
        try {
            this._monitor = Gio.File.new_for_path(`${DIR}/state`)
                .monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, null);
            this._monitor.connect('changed', () => this._read());
        } catch {
            this._poll = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 250, () => {
                this._read();
                return GLib.SOURCE_CONTINUE;
            });
        }
        this._language = this._spoken().now;
        try {
            this._prefs = Gio.File.new_for_path(PREFS).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, null);
            this._prefs.connect('changed', () => this._swapped());
        } catch {
            // No file watcher left: the language still shows while talking.
        }
        this._monitorsId = Main.layoutManager.connect('monitors-changed', () => this._place());
        this._read();
    }

    disable() {
        this._monitor?.cancel();
        this._monitor = null;
        this._prefs?.cancel();
        this._prefs = null;
        if (this._poll)
            GLib.source_remove(this._poll);
        this._poll = 0;
        Main.layoutManager.disconnect(this._monitorsId);
        this._stopLevels();
        this._clearTimers();
        this._pill.destroy();
        this._pill = null;
    }

    _build() {
        this._pill = new St.BoxLayout({style_class: 'dictation-bar-box', reactive: true, visible: false});
        this._cancel = this._button(new St.Icon({icon_name: 'window-close-symbolic', icon_size: 16}), 'cancel', this._words().cancel);
        this._stop = this._button(new St.Widget({
            style_class: 'dictation-stop-mark',
            x_align: Clutter.ActorAlign.CENTER, y_align: Clutter.ActorAlign.CENTER,
        }), 'stop', this._words().stop);
        this._stop.add_style_class_name('stop');
        this._block = new St.BoxLayout({style_class: 'dictation-block', y_align: Clutter.ActorAlign.CENTER});
        this._wave = new St.BoxLayout({style: 'spacing: 4px;', y_align: Clutter.ActorAlign.CENTER, height: BAR_MAX});
        this._bars = this._levels.map(() => {
            const bar = new St.Widget({style_class: 'dictation-level', height: 4, y_align: Clutter.ActorAlign.CENTER, y_expand: true});
            this._wave.add_child(bar);
            return bar;
        });
        this._text = new St.Label({y_align: Clutter.ActorAlign.CENTER});
        this._code = new St.Label({style_class: 'dictation-language', y_align: Clutter.ActorAlign.CENTER, visible: false});
        this._block.add_child(this._text);
        this._block.add_child(this._code);
        this._block.add_child(this._wave);
        for (const child of [this._cancel, this._block, this._stop])
            this._pill.add_child(child);
        Main.layoutManager.addTopChrome(this._pill, {affectsStruts: false, trackFullscreen: false});
        this._pill.connect('notify::width', () => this._place());
    }

    _colour(kind) {
        this._block.style_class = `dictation-block ${kind}`;
        this._text.style_class = kind === 'live' ? 'dictation-clock' : 'dictation-text';
    }

    _button(child, command, name) {
        const button = new St.Button({
            style_class: 'dictation-button', can_focus: false, accessible_name: name,
            child, y_align: Clutter.ActorAlign.CENTER,
        });
        button.connect('clicked', () => {
            try {
                Gio.Subprocess.new([VOXTYPE, 'record', command], Gio.SubprocessFlags.NONE);
            } catch (e) {
                logError(e, 'dictation pill');
            }
        });
        return button;
    }

    _place() {
        const m = Main.layoutManager.primaryMonitor;
        if (!m || !this._pill)
            return;
        this._pill.set_position(
            Math.round(m.x + (m.width - this._pill.width) / 2),
            m.y + m.height - FROM_BOTTOM - Math.round(this._pill.height));
    }

    _load(name) {
        try {
            const [, bytes] = GLib.file_get_contents(`${DIR}/${name}`);
            return new TextDecoder().decode(bytes).trim();
        } catch {
            return '';
        }
    }

    _choices() {
        try {
            const [, bytes] = GLib.file_get_contents(PREFS);
            return JSON.parse(new TextDecoder().decode(bytes)) ?? {};
        } catch {
            return {};
        }
    }

    // The language of the app: what was picked there, or that of the computer. The same rule as language() in app/words.py.
    _ours() {
        const code = this._choices().words ?? GLib.get_language_names()[0].split('_')[0];
        return code in WORDS ? code : 'en';
    }

    _words() {
        return WORDS[this._ours()];
    }

    // {now, two}: the language that is on, and whether there is another to swap to.
    _spoken() {
        try {
            const {pair, now} = this._choices().languages;
            return {now: String(now), two: pair.length > 1};
        } catch {
            return {now: 'en', two: false};
        }
    }

    _swapped() {
        const {now, two} = this._spoken();
        if (now === this._language)
            return;
        this._language = now;
        if (!two || !['idle', 'stopped'].includes(this._state))
            return;
        let name = now.toUpperCase();
        try {
            name = new Intl.DisplayNames([this._ours()], {type: 'language'}).of(now);
        } catch {
            // The code will do.
        }
        this._clearTimers();
        this._note(name, 1200);
    }

    // A few words in the bar for a moment, without buttons.
    _note(message, time) {
        this._wave.hide();
        this._stop.hide();
        this._cancel.hide();
        this._code.hide();
        this._colour('note');
        this._text.text = message;
        this._appear();
        this._hideTimer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, time, () => {
            this._hideTimer = 0;
            this._pill.hide();
            return GLib.SOURCE_REMOVE;
        });
    }

    _read() {
        const state = this._load('state') || 'idle';
        if (state === this._state)
            return;
        const before = this._state;
        this._state = state;
        this._clearTimers();
        if (state === 'recording' || state === 'streaming') {
            this._show(true);
            this._started = GLib.get_monotonic_time();
            this._tick();
            this._timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 500, () => {
                this._tick();
                return GLib.SOURCE_CONTINUE;
            });
            this._startLevels();
        } else if (state === 'idle' || state === 'stopped') {
            this._stopLevels();
            this._finish(before);
        } else {
            this._stopLevels();
            this._show(false);
            this._text.text = this._words().writing;
        }
    }

    _show(listening) {
        this._wave.visible = listening;
        this._stop.visible = listening;
        this._cancel.visible = true;
        const {now, two} = this._spoken();
        this._code.text = now.toUpperCase();
        this._code.visible = listening && two;
        this._colour(listening ? 'live' : 'write');
        this._appear();
    }

    _appear() {
        const was = this._pill.visible;
        this._pill.show();
        this._place();
        if (was)
            return;
        this._pill.set({opacity: 0, translation_y: 14});
        this._pill.ease({opacity: 255, translation_y: 0, duration: 170, mode: Clutter.AnimationMode.EASE_OUT_CUBIC});
    }

    // The daemon writes the outcome around the same moment it goes idle.
    _finish(before) {
        if (before === 'idle') {
            this._pill.hide();
            return;
        }
        this._hideTimer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 120, () => {
            this._hideTimer = 0;
            let message = null;
            try {
                const o = JSON.parse(this._load('outcome.json'));
                if (Date.now() - o.at_ms < 5000)
                    message = this._words()[o.limit_reached ? 'limit' : o.outcome];
            } catch {
                // No outcome file: nothing to say.
            }
            if (!message) {
                this._pill.hide();
                return GLib.SOURCE_REMOVE;
            }
            this._note(message, 2500);
            return GLib.SOURCE_REMOVE;
        });
    }

    _tick() {
        const s = Math.floor((GLib.get_monotonic_time() - this._started) / 1e6);
        this._text.text = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
    }

    _clearTimers() {
        for (const key of ['_timer', '_hideTimer']) {
            if (this[key])
                GLib.source_remove(this[key]);
            this[key] = 0;
        }
    }

    _startLevels() {
        if (this._bridge)
            return;
        try {
            this._bridge = Gio.Subprocess.new([BRIDGE],
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE);
        } catch (e) {
            logError(e, 'dictation pill');
            return;
        }
        this._cancellable = new Gio.Cancellable();
        const lines = new Gio.DataInputStream({base_stream: this._bridge.get_stdout_pipe()});
        let peak = 0, last = 0;
        const next = () => lines.read_line_async(GLib.PRIORITY_DEFAULT, this._cancellable, (s, r) => {
            try {
                const [line] = s.read_line_finish_utf8(r);
                if (line === null)
                    return;
                peak = Math.max(peak, this._peak(line));
                const now = GLib.get_monotonic_time();
                if (now - last >= EVERY) {
                    this._level(peak);
                    [peak, last] = [0, now];
                }
                next();
            } catch {
                // Cancelled, or the bridge ended.
            }
        });
        next();
    }

    _peak(line) {
        try {
            const {peak, rms} = JSON.parse(line);
            return Math.abs(peak ?? rms) || 0;
        } catch {
            return 0;
        }
    }

    _level(peak) {
        if (!this._pill)
            return;
        this._levels.push(Math.min(1, Math.sqrt(peak) * 1.3));
        this._levels.shift();
        this._bars.forEach((bar, i) => {
            bar.height = Math.max(4, Math.round(this._levels[i] * BAR_MAX));
        });
    }

    _stopLevels() {
        this._cancellable?.cancel();
        this._cancellable = null;
        this._bridge?.force_exit();
        this._bridge = null;
        this._levels.fill(0);
        this._bars?.forEach(bar => (bar.height = 4));
    }
}
