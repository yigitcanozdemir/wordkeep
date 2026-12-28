#!/bin/sh
# Installs the package on a clean system and checks that its parts work. Run as root in a throwaway container:
# docker run --rm -v "$PWD:/w:ro" ubuntu:26.04 sh /w/packaging/test-install.sh /w/dist/wordkeep_<version>_amd64.deb
# A container has no desktop: the shortcut, the bar and pasting need a real one.
set -eu
[ -f /.dockerenv ] || [ -n "${container:-}" ] || { echo "Only in a throwaway container: it adds a user and removes packages." >&2; exit 1; }
deb=$1
export DEBIAN_FRONTEND=noninteractive PYTHONDONTWRITEBYTECODE=1
grep PRETTY_NAME /etc/os-release
apt-get update -qq
apt-get install -y -qq --no-install-recommends "$deb" desktop-file-utils appstream systemd udev >/tmp/install.log 2>&1 || { tail -20 /tmp/install.log; exit 1; }
check() { # what it means, then the command
    what=$1; shift
    if "$@" >/tmp/check.log 2>&1; then echo "ok    $what"; else echo "FAIL  $what"; tail -20 /tmp/check.log; exit 1; fi
}
as() { su person -c "XDG_RUNTIME_DIR=/tmp/run-person $1"; }
libraries() { ! ldd /usr/lib/wordkeep/engine/voxtype-* 2>/dev/null | grep 'not found'; }
engine() { as "/usr/lib/wordkeep/engine/voxtype --version" | grep '^voxtype '; }
first_settings() { as "python3 -" < /tmp/first.py; }
reads() { as "/usr/lib/wordkeep/engine/voxtype config get output.mode" | grep paste; }
cleanup() { [ "$(echo "So um I asked them to fix the the tests" | as /usr/lib/wordkeep/cleanup/cleanup.py)" = "So I asked them to fix the tests" ]; }
clipboard() { [ -x /usr/lib/wordkeep/engine/clipboard/wl-copy ] && [ -x /usr/lib/wordkeep/engine/clipboard/wl-paste ] && command -v xclip && [ -x /usr/bin/wl-copy ]; }
service() { ! systemd-analyze --user verify /usr/lib/systemd/user/wordkeep-engine.service 2>&1 | grep -i wordkeep; }
removed() { apt-get remove -y -qq wordkeep && [ ! -e /usr/lib/wordkeep ] && [ -e ~person/.config/voxtype/config.toml ]; }
cat > /tmp/first.py <<'PYTHON'
import sys
sys.path.insert(0, "/usr/lib/wordkeep/app")
import start, store, models, wordkeep
assert store.INSTALLED and store.CLEANUP == "/usr/lib/wordkeep/cleanup/cleanup.py"
assert store.OURS and store.SERVICE == "wordkeep-engine" and start.needed()
m = next(m for m in models.LOCAL if m.name == models.suggested(models.computer()))
start.write_settings(m.engine, m.name)
assert not start.needed() and models.current() == ("local", m)
PYTHON
useradd -m person
install -d -m 700 -o person /tmp/run-person

check "every build of the engine has its libraries" libraries
check "the engine starts" engine
check "the app loads and writes its first settings" first_settings
check "the engine reads them" reads
check "the clean-up works without a model" cleanup
check "the clipboard helper and what it needs" clipboard
check "menu entry" desktop-file-validate /usr/share/applications/io.github.yigitcanozdemir.Wordkeep.desktop
check "software centre entry" appstreamcli validate --no-net /usr/share/metainfo/io.github.yigitcanozdemir.Wordkeep.metainfo.xml
check "service file" service
check "permission rule" udevadm verify /usr/lib/udev/rules.d/70-wordkeep.rules
check "removing it leaves the person's files" removed
echo "Installed and working."
