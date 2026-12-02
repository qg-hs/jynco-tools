#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 2 ]]; then
  echo "Usage: bash nodes/canvasNote/build.sh <Vidora checkout> <new output directory>" >&2
  exit 2
fi
sourceDir=$(cd "$(dirname "$0")" && pwd -P)
exec bash "$sourceDir/../buildNode.sh" "$sourceDir" "$1" "$2"
