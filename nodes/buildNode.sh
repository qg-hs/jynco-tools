#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 3 ]]; then
  echo "Usage: bash nodes/buildNode.sh <plugin directory> <Vidora checkout> <new output directory>" >&2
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

name=${sourceDir##*/}
nodeDir="$temp/packages/nodes/$name"
deps="$host/packages/nodes/director3dNode/node_modules"
mkdir -p "$nodeDir/node_modules" "$temp/apps/web"
cp -R "$sourceDir"/{src,package.json,readme.md,tsconfig.json,vite.config.ts} "$nodeDir/"
ln -s "$host/apps/web/node_modules" "$temp/apps/web/node_modules"
for dependency in "$deps"/* "$deps"/.bin; do
  scope=${dependency##*/}
  if [[ "$scope" == @* ]]; then
    mkdir "$nodeDir/node_modules/$scope"
    for scoped in "$dependency"/*; do ln -s "$scoped" "$nodeDir/node_modules/$scope/"; done
  else
    ln -s "$dependency" "$nodeDir/node_modules/"
  fi
done
for shared in @earendil-works/pi-agent-core @earendil-works/pi-ai @vidora/model-icons; do
  mkdir -p "$nodeDir/node_modules/${shared%/*}"
  if [[ ! -e "$nodeDir/node_modules/$shared" ]]; then
    ln -s "$host/apps/web/node_modules/$shared" "$nodeDir/node_modules/$shared"
  fi
done
(
  cd "$nodeDir"
  node node_modules/.bin/vue-tsc --noEmit
  # Do not write a Vite config cache into the host's dependency tree.
  NODE_ENV=production node node_modules/.bin/vite build --configLoader runner
)
mf="$temp/build/mfPlugins/nodes/$name"
meta="$temp/build/pluginMetadata/nodes/$name"
test -f "$mf/remoteEntry.js" && test -f "$mf/mf-manifest.json" && test -f "$meta/plugin.json"
mkdir "$output"
python3 - "$output/$name.node.zip" "$mf" "$meta" "$nodeDir" "$repo" "$host" <<'PY'
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

output, mf, metadata, source, repo, host = map(Path, sys.argv[1:])
with ZipFile(output, "x", compression=ZIP_DEFLATED) as archive:
    for prefix, folder in (("mf", mf), ("metadata", metadata), ("source", source / "src")):
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                if prefix == "source":
                    archive.write(path, f"source/src/{path.relative_to(folder).as_posix()}")
                else:
                    archive.write(path, f"{prefix}/{path.relative_to(folder).as_posix()}")
    for name in ("package.json", "vite.config.ts", "tsconfig.json", "readme.md"):
        archive.write(source / name, f"source/{name}")
    archive.write(repo / "LICENSE", "licenses/vidora-tools.txt")
    archive.write(host / "LICENSE", "licenses/vidora-app.txt")
    for dep in ("@tabler/icons-vue", "eventsource-parser", "zod"):
        file = host / "packages/nodeScaffold/node_modules" / dep / "LICENSE"
        archive.write(file, f"licenses/{dep.split('/')[-1]}.txt")
    scope = host / "packages/nodeScaffold/node_modules/@module-federation"
    federation = (scope / "vite").resolve().parent
    dependencies = {folder.name: folder for folder in federation.iterdir()}
    runtime_scope = (federation / "runtime").resolve().parent
    dependencies.update({folder.name: folder for folder in runtime_scope.iterdir()})
    core_scope = (runtime_scope / "runtime-core").resolve().parent
    dependencies.update({folder.name: folder for folder in core_scope.iterdir()})
    for name, folder in sorted(dependencies.items()):
        file = folder / "LICENSE"
        if file.is_file():
            archive.write(file, f"licenses/federation-{name}.txt")
PY
