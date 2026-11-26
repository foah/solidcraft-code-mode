# Notes for agents

Read [README.md](README.md), [ROADMAP.md](ROADMAP.md) and [CHANGELOG.md](CHANGELOG.md) first.

## Rules

- **Nothing public without the owner's explicit approval** of the exact text: no push, tag, release, issue,
  pull request or comment (solidcraft#12642, CamCraft#3826 or anywhere else).
- Never use the real SolidCraft installation for tests: set `LOCALAPPDATA` to `appdata/` (as
  `tools/probe.py` does). `plugin test` installs into a scratch folder by itself.
- The benchmark costs money (the full run with Claude Haiku 5.5 cost about 0.50 dollars; a bigger model costs much
  more): run it only after the owner agrees to the cost.
  `bench/README.md` says which bench commands are free (`--dry-run`, `refcheck.py`, `fake_claude.py`).
- Code, comments and docs are in English. A change that users will notice gets a line in `CHANGELOG.md`, under
  the next version.

## Build and check

```sh
tools/build.sh                                        # crate -> component -> manifest -> tests -> plugin check -> codemode.zip
"/c/Program Files/SolidCraft/solidcraft-cli.exe" plugin test codemode
python -I tools/probe.py --install probe/calls1.json  # MCP calls on the isolated install
```

- `WASM_TOOLS` and `SOLIDCRAFT_CLI` (environment variables) set the paths of wasm-tools and `solidcraft-cli` for `tools/build.sh`, `tools/build_prose.sh` and the Python tools. The defaults are `tools/bin/wasm-tools.exe` and the Windows install, when they exist, else `wasm-tools` and `solidcraft-cli` on `PATH` (CI uses this). `CODEMODE_APPDATA` picks another isolated appdata folder for `tools/probe.py` and `tools/gen_manifest.py`.
- `python -I tools/gen_manifest.py --check` verifies that the ids of `tools/commands.txt` exist in the running SolidCraft (exit 1 if not). `python -I tools/third_party.py` regenerates `THIRD-PARTY-LICENSES.txt`: run it when the dependencies change. The build remaps local paths out of the wasm (`--remap-path-prefix`, added with `cargo --config`, which keeps the getrandom cfg of `.cargo/config.toml`); do not use `RUSTFLAGS`.
- The Cargo target folder is `target/` at the root (`CARGO_TARGET_DIR` in `build.sh`, relative to the repository root). Builds go on D:, because C: is almost full.
- `codemode/plugin.json`, `codemode/icons/` and `codemode/tests/` are generated: edit `tools/gen_manifest.py`, `icons/codemode.svg`,
  `tools/commands.txt`, `tools/run_description.txt` or `tools/make_tests.py`, then rebuild.
- After a SolidCraft update, run `plugin check` and `plugin test` again, and check that the 128
  commands in `tools/commands.txt` still exist.

## Traps

- The plugin was named `script` until 2026-11-26 (commands `script.run`, `script.new`, `script.design`); the
  measurements in the README and `bench/README.md` were made under those names. `codemode-prose/` is generated
  by `tools/build_prose.sh` and is not tracked by git.
- The manifest has `"min_host_version": "0.50.0"` (the field, `runtime.ribbon_groups` and the icons need 0.50.0): SolidCraft 0.49.1 refuses the package as an unknown field, so `plugin check` under 0.49.1 fails by design.
- The icon: edit `icons/codemode.svg` (the source), never `codemode/icons/codemode.svg`, which `tools/build.sh` copies. It must follow SolidCraft's icon rules (viewBox 0 0 64 64, palette `source` colours or `currentColor`, round caps and joins); `plugin check` reports a bad one.
- No WASI import is allowed:
  - `getrandom` needs the `custom` backend (`codemode-src/.cargo/config.toml`, with `__getrandom_v03_custom` in `lib.rs`);
  - Boa has no default features (no ICU);
  - `Date.now` needs `FixedClock`, otherwise it traps with `unreachable`.
- A failed command undoes the whole call, even inside `try/catch`. Do not write vocabulary that
  "tries and falls back".
- `runtime.commands` holds at most 128 exact ids, and the list is full: adding one means taking one out.
  Follow [tools/commands.md](tools/commands.md) (criteria, evidence, checks, and the table of changes).
- `file.new` needs the `file` command group: install with `"command_groups": ["file"]` (as `probe.py` does).
  In headless mode (0.49.1) the grant is lost when the session ends: install again in each session
  (`bench/proxy.py --zip` does). A test that installs and calls in the same session does not see it.
- The `code` description is `tools/run_description.txt` (TypeScript declarations since 2026-11-26);
  the older prose is `tools/run_description_prose.txt`, built by `tools/build_prose.sh` for the bench.
- `component.list` counts as an edit command, so `design` is an edit entry.
- `plugin.install` needs the `.zip` (a folder is refused). Its `approve` object does not accept `fuel`.
- Host calls and time: an ordinary command entry gets 256 host calls and `deadline_ms` (30 s at most), and a
  big script goes over both ("plugin limit exceeded: host call count"; one two-plate script needed 743 calls, about 28 s).
  So `run` is a long job (`"job": true` in `tools/gen_manifest.py`: 1,048,576 calls, 10 minutes, cancellable); keep it, and
  keep `new` and `design` short. `__cmd` in `prelude.js` reports `control.progress` once per command (only in `run`, so
  `new` and `design` make no extra host call); the message carries the script line, read in `lib.rs` from Boa's stack
  (`Error().stack` is empty in Boa 0.21). The fraction is only a guess, `n / (n + 50)`, because the total is unknown.
- Boa's line numbers are wrong for `ReferenceError`: `lib.rs` looks for the first line that holds the name.
- On Windows, the Bash tool of Claude Code may cut a command longer than about 8 KB: put long scripts in a file first.
