#!/usr/bin/env bash
# Retry failed boots and keep the first verified process running.
set -eu
repo_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
exec "$repo_dir/run_game.sh" --attempts "${RETRY_ATTEMPTS:-8}" "$@"
