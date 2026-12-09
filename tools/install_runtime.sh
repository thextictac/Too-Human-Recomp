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
# The GPU plugin (librexgpu-xenos.so) is built separately and the game loads it
# from the build directory, so install it in both locations as well.
#
# Usage: tools/install_runtime.sh [path/to/librexruntime.so]
set -euo pipefail

repo_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
sdk_out=/home/nick/toolchains/rexglue-sdk/out/linux-amd64/Release
source_lib=${1:-$sdk_out/librexruntime.so}
source_gpu=${2:-$sdk_out/librexgpu-xenos.so}

for library in "$source_lib" "$source_gpu"; do
  if [ ! -f "$library" ]; then
    echo "library not found: $library" >&2
    exit 1
  fi
done

install_lib() {
  local source=$1
  local dest=$2
  mkdir -p "$(dirname "$dest")"
  # Atomic replace so a running game keeps its already-mapped inode.
  cp "$source" "$dest.new"
  mv "$dest.new" "$dest"
  echo "installed $(basename "$dest") -> $dest"
}

for dest in "$repo_dir/port/out/sdk-linux-amd64/lib" \
            "$repo_dir/port/out/build/linux-amd64-release"; do
  install_lib "$source_lib" "$dest/librexruntime.so"
  install_lib "$source_gpu" "$dest/librexgpu-xenos.so"
done

sha256sum "$source_lib" \
  "$repo_dir/port/out/sdk-linux-amd64/lib/librexruntime.so" \
  "$repo_dir/port/out/build/linux-amd64-release/librexruntime.so" \
  "$source_gpu" \
  "$repo_dir/port/out/sdk-linux-amd64/lib/librexgpu-xenos.so" \
  "$repo_dir/port/out/build/linux-amd64-release/librexgpu-xenos.so"
