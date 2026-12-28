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
notes=$(mktemp)
trap 'rm -f "${notes:?}"' EXIT
# What is under "Unreleased" gets the number. A stable version also takes in the notes of its own early versions.
awk -v v="$version" -v today="$today" '
    /^## / {
        early = index(v, "-") == 0 && index($2, v "-") == 1
        if ($0 == "## Unreleased" || early) {
            mine = 1
            if (!done++) print "## " v " (" today ")"; else getline
            next
        }
        mine = 0
    }
    mine && NF { text = 1 }
    { print }
    END { exit !text }' CHANGELOG.md > "$notes" || fail 'CHANGELOG.md has nothing under "## Unreleased"'
kind=stable
[ "$system" = "$version" ] || kind=development
sed -i "s/^VERSION = .*/VERSION = \"$version\"/" app/store.py
cat "$notes" > CHANGELOG.md
sed -i "s|^  <releases>\$|&\n    <release version=\"$system\" type=\"$kind\" date=\"$today\"/>|" "$info"
packaging/release-notes.sh "v$version"
