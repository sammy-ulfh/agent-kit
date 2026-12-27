#!/usr/bin/env bash
# agent-kit: thin wrapper; the logic lives in .agent-kit/hooks/integrate.py (reads .agent-kit/config.toml).
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec python3 "$here/.agent-kit/hooks/integrate.py" "$@"
