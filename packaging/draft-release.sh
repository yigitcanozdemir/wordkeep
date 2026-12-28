#!/bin/sh
# Makes a draft release from the package GitHub built for a tag. Read the draft on GitHub, then publish it there.
# A version with a dash, such as v0.2.0-beta.1, becomes an early release: people who take the newest stable one never get it.
# A stable one also carries the signed list that installed apps update from. The key for it is on the maintainer's computer only.
# Usage: packaging/draft-release.sh v0.1.0
set -eu
cd "$(dirname "$0")/.."
tag=$1
work=$(mktemp -d)
trap 'rm -rf "${work:?}"' EXIT
packaging/release-notes.sh "$tag" > "$work/notes.md"
commit=$(git rev-parse "$tag^{commit}")
run=$(gh run list --workflow release.yml --event push --branch "$tag" --commit "$commit" --status success --limit 1 --json databaseId --jq '.[0].databaseId')
[ -n "$run" ] || { echo "GitHub has not finished a good build of $tag" >&2; exit 1; }
gh run download "$run" --name package --dir "$work/package"
(cd "$work/package" && sha256sum -c SHA256SUMS)
early=
case $tag in
    *-*) early=--prerelease ;;
    *)
        [ -f packaging/wordkeep.asc ] || { echo "A stable version needs packaging/wordkeep.asc, or nobody gets updates" >&2; exit 1; }
        dpkg-deb --fsys-tarfile "$work"/package/*.deb | tar -xO ./usr/share/keyrings/wordkeep.asc | cmp - packaging/wordkeep.asc
        key=$(gpg --show-keys --with-colons packaging/wordkeep.asc | sed -n 's/^fpr:*\([0-9A-F]*\):$/\1/p' | head -1)
        packaging/apt-index.sh "$work/package" "$key"
        # What the installed app will do: trust this key and no other.
        gpg --dearmor < packaging/wordkeep.asc > "$work/key.gpg"
        gpgv --keyring "$work/key.gpg" "$work/package/InRelease"
        ;;
esac
gh release create "$tag" "$work"/package/* --draft ${early:+"$early"} --verify-tag --title "Wordkeep ${tag#v}" --notes-file "$work/notes.md"
