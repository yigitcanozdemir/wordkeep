#!/bin/sh
# Writes a new version into the app, the software centre entry and CHANGELOG.md. Commit the result in a pull request, then tag it on main.
# Usage: packaging/new-version.sh 0.2.0-beta.1    (an early version)
#        packaging/new-version.sh 0.2.0           (a stable one)
set -eu
cd "$(dirname "$0")/.."
version=$1
today=$(date +%F)
info=packaging/io.github.yigitcanozdemir.Wordkeep.metainfo.xml
fail() { echo "$1" >&2; exit 1; }
echo "$version" | grep -Eqx '[0-9]+\.[0-9]+\.[0-9]+(-(alpha|beta|rc)\.[0-9]+)?' || fail "A version looks like 0.2.0 or 0.2.0-beta.1"
old=$(sed -n 's/^VERSION = "\(.*\)"$/\1/p' app/store.py)
# 0.2.0~beta.1 comes before 0.2.0 for apt and the software centre. With a dash it would come after.
system=$(echo "$version" | tr - '~')
dpkg --compare-versions "$system" gt "$(echo "$old" | tr - '~')" || fail "$version is not newer than $old"
grep -qx '## Unreleased' CHANGELOG.md || fail 'CHANGELOG.md has no "## Unreleased" with what changed'
kind=stable
[ "$system" = "$version" ] || kind=development
sed -i "s/^VERSION = .*/VERSION = \"$version\"/" app/store.py
sed -i "s/^## Unreleased\$/## $version ($today)/" CHANGELOG.md
sed -i "s|^  <releases>\$|&\n    <release version=\"$system\" type=\"$kind\" date=\"$today\"/>|" "$info"
packaging/release-notes.sh "v$version"
