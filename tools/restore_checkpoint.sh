#!/usr/bin/env bash
# Restore a saved campaign checkpoint into a user-data root.
#
# Usage:
#   tools/restore_checkpoint.sh <checkpoint-dir> [destination]
#
# The checkpoint directories live in checkpoints/ and are complete user-data
# roots. Without a destination the usual launcher root (port/userdata) is used,
# which is where tools/launch.py looks by default. The destination is replaced,
# so this refuses to overwrite it unless it is empty or holds a previous save
# from this project - move anything else out of the way first.
set -euo pipefail

repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
checkpoints="$repo/checkpoints"

if [[ $# -lt 1 || $# -gt 2 ]]; then
  echo "usage: $0 <checkpoint-dir> [destination]" >&2
  echo >&2
  echo "available checkpoints:" >&2
  find "$checkpoints" -mindepth 1 -maxdepth 1 -type d -printf '  %f\n' | sort >&2
  exit 2
fi

source_dir="$checkpoints/${1%/}"
if [[ ! -d "$source_dir" ]]; then
  echo "no such checkpoint: ${1}" >&2
  exit 1
fi

destination=${2:-"$repo/port/userdata"}
# Resolve the destination only after confirming it is safe to replace.
if [[ -e "$destination" ]]; then
  if [[ -L "$destination" ]]; then
    destination=$(readlink -f "$destination")
  fi
  if [[ -d "$destination" ]] && [[ -n "$(ls -A "$destination" 2>/dev/null)" ]]; then
    marker="$destination/B13EBABEBABEBABE/4D5307DE/00000001/TH1_SaveGame0/savegame.txt"
    if [[ ! -f "$marker" ]]; then
      echo "refusing to replace non-empty directory without a Too Human save: $destination" >&2
      echo "choose another destination or move it aside first" >&2
      exit 1
    fi
    echo "replacing existing user data in $destination"
    rm -rf -- "$destination"
  fi
fi

mkdir -p "$(dirname -- "$destination")"
cp -a -- "$source_dir" "$destination"
save="$destination/B13EBABEBABEBABE/4D5307DE/00000001/TH1_SaveGame0/savegame.txt"
echo "restored $(basename -- "$source_dir") -> $destination"
echo "save sha256: $(sha256sum -- "$save" | cut -d' ' -f1)"
