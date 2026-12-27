#!/bin/sh
# Makes a draft release from the package GitHub built for a tag. Read the draft on GitHub, then publish it there.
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
gh release create "$tag" "$work"/package/* --draft --verify-tag --title "Wordkeep ${tag#v}" --notes-file "$work/notes.md"
