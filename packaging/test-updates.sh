#!/bin/sh
# An installed Wordkeep gets a newer one through apt, and refuses a source somebody changed. With a key made for the test. As root in a throwaway container:
# docker run --rm -v "$PWD:/w:ro" ubuntu:26.04 sh /w/packaging/test-updates.sh /w/dist/wordkeep_<version>_amd64.deb
set -eu
[ -f /.dockerenv ] || [ -n "${container:-}" ] || { echo "Only in a throwaway container: it changes the package sources." >&2; exit 1; }
deb=$1 here=$(cd "$(dirname "$0")" && pwd)
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends apt-utils gnupg python3 >/tmp/install.log 2>&1 || { tail -20 /tmp/install.log; exit 1; }
export GNUPGHOME=/tmp/keys
mkdir -m 700 $GNUPGHOME
key() { gpg --batch --quiet --passphrase '' --quick-generate-key "$1" ed25519 sign never 2>/dev/null; gpg --list-keys --with-colons "$1" | sed -n 's/^fpr:*\([0-9A-F]*\):$/\1/p' | head -1; }
ours=$(key ours@example.com) theirs=$(key theirs@example.com)

# The same package twice, with an older and a newer number, and without what it needs: that has its own test.
dpkg-deb -R "$deb" /tmp/tree
rm -rf /tmp/tree/usr/lib/wordkeep/engine
sed -i '/^Depends:/d; /^Recommends:/d' /tmp/tree/DEBIAN/control
install -D -m 644 "$here/wordkeep.sources" /tmp/tree/etc/apt/sources.list.d/wordkeep.sources
sed -i 's|^URIs:.*|URIs: http://localhost:8000/latest/download|' /tmp/tree/etc/apt/sources.list.d/wordkeep.sources
echo /etc/apt/sources.list.d/wordkeep.sources > /tmp/tree/DEBIAN/conffiles
mkdir -p /tmp/tree/usr/share/keyrings /tmp/files
gpg --armor --export "$ours" > /tmp/tree/usr/share/keyrings/wordkeep.asc
pack() { sed -i "s/^Version:.*/Version: $1/" /tmp/tree/DEBIAN/control; dpkg-deb --root-owner-group -Zgzip -z1 --build /tmp/tree "$2" >/dev/null; }
pack '9.0.0~beta.1' /tmp/old.deb
pack 9.0.0 /tmp/files/wordkeep_9.0.0_amd64.deb

# Like GitHub, the fixed address sends apt on to another one.
cat > /tmp/serve.py <<'PYTHON'
import http.server
import os
os.chdir("/tmp/files")
class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/latest/download/"):
            self.send_response(302)
            self.send_header("Location", "http://localhost:8000/" + self.path.removeprefix("/latest/download/"))
            self.send_header("Content-Length", "0")
            self.end_headers()
        else:
            super().do_GET()
http.server.ThreadingHTTPServer(("localhost", 8000), Handler).serve_forever()
PYTHON
python3 /tmp/serve.py >/tmp/serve.log 2>&1 &
sleep 1
apt-get install -y -qq /tmp/old.deb >/tmp/install.log 2>&1 || { tail -20 /tmp/install.log; exit 1; }
has() { dpkg-query -W -f '${Version}' wordkeep; }
ask() { rm -rf /var/lib/apt/lists/localhost*; apt-get -o Acquire::Languages=none -o APT::Update::Error-Mode=any -o Dir::Etc::sourcelist=/dev/null update >/tmp/ask.log 2>&1; }
fail() { echo "FAIL  $1"; cat /tmp/ask.log; exit 1; }

"$here/apt-index.sh" /tmp/files "$theirs"
if ask; then fail "a source signed by somebody else is refused"; fi
echo "ok    a source signed by somebody else is refused"
"$here/apt-index.sh" /tmp/files "$ours"
cp /tmp/files/Packages /tmp/Packages
sed -i 's/^Version: 9.0.0/Version: 9.0.1/' /tmp/files/Packages
if ask; then fail "a changed list is refused"; fi
echo "ok    a changed list is refused"
cp /tmp/Packages /tmp/files/Packages
ask || fail "the signed list is read"
echo "ok    the signed list is read"
cp /tmp/files/*.deb /tmp/good.deb
printf x | dd of="$(ls /tmp/files/*.deb)" bs=1 seek=5000 conv=notrunc 2>/dev/null
if apt-get install -y -qq --only-upgrade wordkeep >/tmp/ask.log 2>&1; then fail "a changed package is refused"; fi
[ "$(has)" = '9.0.0~beta.1' ] || fail "a changed package is not installed"
echo "ok    a changed package is refused"
cp /tmp/good.deb /tmp/files/wordkeep_9.0.0_amd64.deb
ask || fail "the list is read again"
apt-get upgrade -y -qq >/tmp/ask.log 2>&1 || fail "the update installs"
[ "$(has)" = 9.0.0 ] || fail "the newer version is there"
echo "ok    the early version became the stable one"
apt-get purge -y -qq wordkeep >/tmp/ask.log 2>&1
[ ! -e /etc/apt/sources.list.d/wordkeep.sources ] || fail "removing it takes the source away"
echo "ok    removing it takes the source away"
echo "Updates arrive."
