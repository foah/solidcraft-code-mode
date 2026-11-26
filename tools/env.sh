# Sourced by build.sh and build_prose.sh, from the repository root.
# WASM_TOOLS, SOLIDCRAFT_CLI and PYTHON can be set by the caller (an absolute path, or a name found on PATH).
# Defaults when unset: tools/bin/wasm-tools(.exe) and the Windows install of SolidCraft if they exist, else the bare names.
if [ -z "${WASM_TOOLS:-}" ]; then
  if [ -x tools/bin/wasm-tools.exe ]; then WASM_TOOLS=tools/bin/wasm-tools.exe
  elif [ -x tools/bin/wasm-tools ]; then WASM_TOOLS=tools/bin/wasm-tools
  else WASM_TOOLS=wasm-tools
  fi
fi
if [ -z "${SOLIDCRAFT_CLI:-}" ]; then
  if [ -x "/c/Program Files/SolidCraft/solidcraft-cli.exe" ]; then SOLIDCRAFT_CLI="/c/Program Files/SolidCraft/solidcraft-cli.exe"
  else SOLIDCRAFT_CLI=solidcraft-cli
  fi
fi
if [ -z "${PYTHON:-}" ]; then
  # `python` first: on Windows, `python3` can be the Microsoft Store stub.
  if python -c '' >/dev/null 2>&1; then PYTHON=python; else PYTHON=python3; fi
fi
