#!/bin/sh
# The bench's prose variant: the same codemode.wasm, with the older `code` description of
# tools/run_description_prose.txt (the vocabulary in prose, the default until 2026-11-26),
# packed as codemode-prose.zip. Run tools/build.sh first. The codemode-prose/ folder is generated and ignored by git.
set -e
cd "$(dirname "$0")/.."
. tools/env.sh
mkdir -p codemode-prose
cp codemode/codemode.wasm codemode-prose/
mkdir -p codemode-prose/icons
cp icons/codemode.svg codemode-prose/icons/codemode.svg
"$PYTHON" -I tools/gen_manifest.py --desc run_description_prose.txt --out codemode-prose
"$SOLIDCRAFT_CLI" plugin check codemode-prose
"$PYTHON" -I -c "import zipfile; z = zipfile.ZipFile('codemode-prose.zip', 'w', zipfile.ZIP_DEFLATED); [z.write('codemode-prose/' + f, f) for f in ('plugin.json', 'codemode.wasm', 'icons/codemode.svg')]; z.close()"
