#!/bin/sh
# Builds dist/wordkeep_<version>_amd64.deb. Engine files are downloaded once into dist/engine and checked.
# Usage: packaging/build-deb.sh [folder with engine files already downloaded]
set -eu
cd "$(dirname "$0")/.."
version=$(sed -n 's/^VERSION = "\(.*\)"$/\1/p' app/store.py)
# For apt, 0.2.0~beta.1 comes before 0.2.0. The file keeps the dash, because GitHub renames a "~".
system_version=$(echo "$version" | tr - '~')
from=https://github.com/peteonrails/voxtype/releases/download
engine=${1:-dist/engine}
mkdir -p dist "$engine"
grep -v '^#' packaging/engine.sha256 | while read -r _sum file; do
    tag=$(echo "$file" | sed 's/^voxtype-\([0-9.]*\)-.*/v\1/')
    [ -f "$engine/$file" ] || curl -fsSL --retry 3 -o "$engine/$file" "$from/$tag/$file"
done
(cd "$engine" && grep -v '^#' "$OLDPWD/packaging/engine.sha256" | sha256sum -c --quiet)

root=$(mktemp -d)
trap 'rm -rf "${root:?}"' EXIT
chmod 755 "$root"
lib=$root/usr/lib/wordkeep share=$root/usr/share id=io.github.yigitcanozdemir.Wordkeep
put() { install -D -m "$1" "$2" "$3"; }
for f in app/*.py app/*.css app/*.svg app/*.bin app/words/*.json; do put 644 "$f" "$lib/$f"; done
put 755 cleanup/cleanup.py "$lib/cleanup/cleanup.py"
grep -v '^#' packaging/engine.sha256 | while read -r _sum file; do
    put 755 "$engine/$file" "$lib/engine/voxtype-${file#voxtype-*-linux-x86_64-}"
done
put 755 packaging/engine.sh "$lib/engine/voxtype"
put 755 packaging/wordkeep.sh "$root/usr/bin/wordkeep"
put 644 packaging/wordkeep-engine.service "$root/usr/lib/systemd/user/wordkeep-engine.service"
put 644 packaging/70-wordkeep.rules "$root/usr/lib/udev/rules.d/70-wordkeep.rules"
put 644 packaging/modules-load.conf "$root/usr/lib/modules-load.d/wordkeep.conf"
put 644 packaging/$id.desktop "$share/applications/$id.desktop"
put 644 packaging/$id.metainfo.xml "$share/metainfo/$id.metainfo.xml"
put 644 app/icon.svg "$share/icons/hicolor/scalable/apps/$id.svg"
put 644 fonts/MonaSans.ttf "$share/fonts/truetype/wordkeep/MonaSans.ttf"
for f in overlay/*; do put 644 "$f" "$share/gnome-shell/extensions/wordkeep@wordkeep.local/${f#overlay/}"; done
put 644 LICENSE "$share/doc/wordkeep/copyright"
for f in licenses/*; do put 644 "$f" "$share/doc/wordkeep/$f"; done
mkdir -p "$root/DEBIAN"
# Updates come from the newest stable release. Before the first one there is nothing at that address, and apt would complain every day.
if [ -f packaging/wordkeep.asc ] && grep -q 'type="stable"' packaging/$id.metainfo.xml; then
    put 644 packaging/wordkeep.asc "$share/keyrings/wordkeep.asc"
    put 644 packaging/wordkeep.sources "$root/etc/apt/sources.list.d/wordkeep.sources"
    echo /etc/apt/sources.list.d/wordkeep.sources > "$root/DEBIAN/conffiles"
fi
size=$(du -sk "$root" | cut -f1)
sed -e "s/@VERSION@/$system_version/" -e "s/@SIZE@/$size/" packaging/deb/control > "$root/DEBIAN/control"
put 755 packaging/deb/postinst "$root/DEBIAN/postinst"
deb=dist/wordkeep_${version}_amd64.deb
dpkg-deb --root-owner-group -Zzstd --build "$root" "$deb"
echo "$deb"
