#!/bin/sh
# Looks for mistakes in the Python, the shell scripts and the GitHub workflows. CI runs the same.
# The tools: pip install --require-hashes -r .github/lint/requirements.txt
set -eu
cd "$(dirname "$0")/.."
ruff check --no-cache .
shellcheck scripts/*.sh packaging/*.sh packaging/deb/postinst
zizmor --offline --quiet .github
echo "No mistakes found."
