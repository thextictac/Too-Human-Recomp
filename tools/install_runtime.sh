#!/usr/bin/env bash
# Install the freshly built, patched SDK runtime into both places the port uses.
#
# `toohuman` links the isolated SDK install under port/out/sdk-linux-amd64 and
# also has a POST_BUILD step that copies rex::runtime next to the executable.
# Building the SDK updates out/linux-amd64/Release, but neither of those copy
# that build, so without this step a rebuilt `toohuman` silently runs a stale
# runtime from the install tree (losing every patch in
# patches/rexglue-runtime-patches.patch).
#
# Usage: tools/install_runtime.sh [path/to/librexruntime.so]
set -euo pipefail

repo_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
source_lib=${1:-/home/nick/toolchains/rexglue-sdk/out/linux-amd64/Release/librexruntime.so}

if [ ! -f "$source_lib" ]; then
  echo "runtime not found: $source_lib" >&2
  exit 1
fi

install_lib() {
  local dest=$1
  mkdir -p "$(dirname "$dest")"
  # Atomic replace so a running game keeps its already-mapped inode.
  cp "$source_lib" "$dest.new"
  mv "$dest.new" "$dest"
  echo "installed $(basename "$dest") -> $dest"
}

install_lib "$repo_dir/port/out/sdk-linux-amd64/lib/librexruntime.so"
install_lib "$repo_dir/port/out/build/linux-amd64-release/librexruntime.so"

sha256sum "$source_lib" \
  "$repo_dir/port/out/sdk-linux-amd64/lib/librexruntime.so" \
  "$repo_dir/port/out/build/linux-amd64-release/librexruntime.so"
