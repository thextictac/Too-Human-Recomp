#!/usr/bin/env bash
# Start one game process and supervise it through startup and play.
set -eu
repo_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
exec python3 "$repo_dir/tools/launch.py" "$@"
