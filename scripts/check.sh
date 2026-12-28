#!/bin/sh
# Everything that must pass before a commit. CI runs the same.
set -eu
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
for f in app/*.py cleanup/*.py scripts/*.py tests/*.py; do
    python3 -c 'import sys; compile(open(sys.argv[1], encoding="utf-8").read(), sys.argv[1], "exec")' "$f"
done
python3 -m unittest discover -s tests
# The app, the software centre entry and the changelog name the same version.
packaging/release-notes.sh "v$(sed -n 's/^VERSION = "\(.*\)"$/\1/p' app/store.py)" >/dev/null
# A home folder or a mounted disk in a tracked file is somebody's own path.
if git grep --untracked -nIE '/(home|media|mnt)/[A-Za-z0-9]' -- . ':!scripts/check.sh'; then
    echo "A personal path is in the files above." >&2
    exit 1
fi
echo "All checks passed."
