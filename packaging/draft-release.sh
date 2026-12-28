#!/bin/sh
# Makes a draft release from the package GitHub built for a tag. Read the draft on GitHub, then publish it there.
# A version with a dash, such as v0.2.0-beta.1, becomes an early release: people who take the newest stable one never get it.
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
for deb in "$work"/package/*.deb; do
    # GitHub signed what it built. This is that file, from that workflow and that tag.
    gh attestation verify "$deb" --repo yigitcanozdemir/wordkeep --signer-workflow yigitcanozdemir/wordkeep/.github/workflows/release.yml --source-ref "refs/tags/$tag" >/dev/null
done
case $tag in *-*) early=--prerelease ;; *) early= ;; esac
gh release create "$tag" "$work"/package/* --draft ${early:+"$early"} --verify-tag --title "Wordkeep ${tag#v}" --notes-file "$work/notes.md"
