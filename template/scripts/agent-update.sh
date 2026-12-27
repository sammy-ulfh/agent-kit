#!/usr/bin/env bash
# agent-kit: update the kit to the latest commit on its `main` branch.
#   scripts/agent-update.sh [extra copier options, e.g. --defaults]
# The explicit ref matters: without it Copier prefers the newest tag, or stays on the old commit.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

if [ -n "$(git status --porcelain)" ]; then
  echo "✗ The working tree has uncommitted or untracked changes: commit or stash them first." >&2
  exit 1
fi
if ! command -v copier >/dev/null; then
  echo "✗ Copier is not installed: run \`pipx install copier\` (or \`uv tool install copier\`)." >&2
  exit 1
fi
# exec: the update may replace this very file, so bash must not keep reading it.
exec copier update --trust --vcs-ref main "$@"
