#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 3 ]]; then
  echo "Usage: bash nodes/buildNode.sh <plugin directory> <Jynco checkout> <new output directory>" >&2
  exit 2
fi
sourceDir=$(cd "$1" && pwd -P)
host=$(cd "$2" && pwd -P)
repo=$(cd "$(dirname "$0")/.." && pwd -P)
output="$3"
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
  # Do not write a Vite config cache into the host's dependency tree.
  node node_modules/.bin/vite build --configLoader runner
)
shopt -s nullglob
bundles=("$temp"/dist/*.umd.js)
[[ ${#bundles[@]} == 1 ]]
file=${bundles[0]##*/}
mkdir "$output"
{
  cat "${bundles[0]}"
  printf '\n/*!\n%s license\n' "${file%.umd.js}"
  cat "$repo/LICENSE"
  printf '\nJynco scaffold and upstream attribution\n'
  cat "$host/LICENSE" "$host/thirdPartyNotices.txt"
  for dep in @tabler/icons-vue eventsource-parser zod; do
    printf '\n%s\n' "$dep"
    cat "$host/packages/nodeScaffold/node_modules/$dep/LICENSE"
  done
  printf '\n*/\n'
} > "$output/$file"
