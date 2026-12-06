#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
if (( $# > 1 )) || [[ "${1:-}" != "" && "${1:-}" != "--open" ]]; then
  printf 'Usage: %s [--open]\n' "$0" >&2
  exit 2
fi
if [[ "$(uname -s)" != Darwin ]]; then
  echo 'A Mac with Xcode is required to prepare this project.' >&2
  exit 1
fi
bash "$root/byetunes-standalone/prepare.sh"
if [[ "${1:-}" == --open ]]; then
  open "$root/byetunes-standalone/ByeTunes/MusicManager.xcodeproj"
fi
