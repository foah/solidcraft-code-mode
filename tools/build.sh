#!/bin/sh
# Rebuild the plugin package in codemode/: wasm, component, manifest, test cases, then codemode.zip.
# WASM_TOOLS and SOLIDCRAFT_CLI override the tools (see tools/env.sh).
set -e
cd "$(dirname "$0")/.."
. tools/env.sh

# Local paths must not end up in the wasm (panic locations hold the cargo registry and toolchain paths):
# remap them to neutral prefixes. The Windows form of each path is what rustc sees under Git Bash.
native() { if command -v cygpath >/dev/null 2>&1; then cygpath -w "$1"; else printf '%s\n' "$1"; fi; }
CARGO_DIR=$(native "${CARGO_HOME:-$HOME/.cargo}")
SYSROOT=$(native "$(rustc --print sysroot)")
COMMIT=$(rustc -vV | sed -n 's/^commit-hash: //p')
REPO=$(native "$(pwd)")
# Later entries win in rustc, so the rust-src one (the more specific) comes after the sysroot one.
REMAP="'--remap-path-prefix=$CARGO_DIR=/cargo', '--remap-path-prefix=$REPO=/src', '--remap-path-prefix=$SYSROOT=/rustc', '--remap-path-prefix=$SYSROOT/lib/rustlib/src/rust=/rustc/$COMMIT'"

# The target folder is <repo>/target, whatever the clone's location (cargo resolves it from codemode-src/).
# --config adds the remap flags to the `rustflags` of codemode-src/.cargo/config.toml (cargo concatenates the
# arrays; a RUSTFLAGS variable would replace them and lose the getrandom cfg).
(cd codemode-src && CARGO_TARGET_DIR=../target cargo build --release --target wasm32-unknown-unknown \
  --config "target.wasm32-unknown-unknown.rustflags=[$REMAP]")
"$WASM_TOOLS" component new target/wasm32-unknown-unknown/release/codemode.wasm -o codemode/codemode.wasm
"$PYTHON" -I tools/gen_manifest.py
mkdir -p codemode/icons
cp icons/codemode.svg codemode/icons/codemode.svg
"$PYTHON" -I tools/make_tests.py
"$SOLIDCRAFT_CLI" plugin check codemode
# The licence files sit at the top of the zip, next to plugin.json and codemode.wasm; the icon is at icons/codemode.svg.
"$PYTHON" -I -c "
import zipfile
z = zipfile.ZipFile('codemode.zip', 'w', zipfile.ZIP_DEFLATED)
for f in ('plugin.json', 'codemode.wasm'):
    z.write('codemode/' + f, f)
z.write('codemode/icons/codemode.svg', 'icons/codemode.svg')
for f in ('LICENSE-MIT', 'LICENSE-APACHE', 'THIRD-PARTY-LICENSES.txt'):
    z.write(f, f)
z.close()
"
