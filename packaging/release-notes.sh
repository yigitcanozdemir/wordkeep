#!/bin/sh
# Prints the notes of one version from CHANGELOG.md. Fails when the tag, the version in the app and the notes do not belong together.
# Usage: packaging/release-notes.sh v0.1.0
set -eu
cd "$(dirname "$0")/.."
version=${1#v}
fail() { echo "$1" >&2; exit 1; }
[ "v$version" = "$1" ] || fail "A tag looks like v0.1.0"
[ "$version" = "$(sed -n 's/^VERSION = "\(.*\)"$/\1/p' app/store.py)" ] || fail "app/store.py has another version than $1"
grep -q "<release version=\"$(echo "$version" | tr - '~')\"" packaging/io.github.yigitcanozdemir.Wordkeep.metainfo.xml || fail "The metainfo file does not know version $version"
notes=$(awk -v v="$version" '/^## /{on = ($2 == v); next} on' CHANGELOG.md | sed '/./,$!d')
[ -n "$notes" ] || fail "CHANGELOG.md has no notes under \"## $version\""
printf '%s\n' "$notes"
