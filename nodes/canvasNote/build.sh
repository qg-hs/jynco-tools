#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 2 ]]; then
  echo "Usage: bash nodes/canvasNote/build.sh <Jynco checkout> <new output directory>" >&2
  exit 2
fi
host=$(cd "$1" && pwd -P)
sourceDir=$(cd "$(dirname "$0")" && pwd -P)
repo=$(cd "$sourceDir/../.." && pwd -P)
output="$2"
if [[ -e "$output" || -L "$output" ]]; then
  echo "Output directory must not exist: $output" >&2
  exit 2
fi
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT

cp -R "$sourceDir"/{src,package.json,readme.md,tsconfig.json,vite.config.ts} "$temp/"
ln -s "$host/packages/nodes/director3dNode/node_modules" "$temp/node_modules"
(
  cd "$temp"
  node node_modules/.bin/vue-tsc --noEmit
  # Avoid Vite's bundled config loader creating a cache in the shared dependency tree.
  node node_modules/.bin/vite build --configLoader runner
)
mkdir "$output"
{
  cat "$temp/dist/canvasNote.umd.js"
  printf '\n/*!\ncanvasNote license\n'
  cat "$repo/LICENSE"
  printf '\nJynco scaffold and upstream attribution\n'
  cat "$host/LICENSE" "$host/thirdPartyNotices.txt"
  for dep in @tabler/icons-vue eventsource-parser zod; do
    printf '\n%s\n' "$dep"
    cat "$host/packages/nodeScaffold/node_modules/$dep/LICENSE"
  done
  printf '\n*/\n'
} > "$output/canvasNote.umd.js"
