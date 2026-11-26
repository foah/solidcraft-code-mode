# Code Mode plugin for SolidCraft

A [SolidCraft](https://github.com/tangency-labs/solidcraft) plugin that adds a script mode to the MCP
server. An AI agent writes one short JavaScript script per step (`box`, `hole`, `sketch`, `fillet`,
`part`, ...), and the reply lists what changed. One script replaces many tool calls.

The JavaScript engine is [Boa](https://github.com/boa-dev/boa), compiled into a Wasm component. It
runs in SolidCraft's plugin sandbox, so nothing is added to the app itself.

Status: first release, 0.1.0 (see [CHANGELOG.md](CHANGELOG.md)). It requires SolidCraft 0.50.0 or later, and
is tested with SolidCraft 0.50.0 on Windows 11, and by the CI on Linux.

## Why

[solidcraft#12642](https://github.com/tangency-labs/solidcraft/pull/12642) proposed a script mode
(scx) for agents, with Python scripts run by Monty. In its measurements, the script mode cost 59 %
less and needed 58 % fewer calls than the classic tools. The method and the benchmark are in
`docs/scx-hybrid` ([#12522](https://github.com/tangency-labs/solidcraft/pull/12522)).
The pull request was closed because SolidCraft will not ship a script interpreter.

This plugin keeps the idea and moves the interpreter out of the app: it is a separate package that
you install only if you want it.

## Measured

### A part from a photo

Claude Sonnet 5.5 in Claude Code gets a photo of a 4WD robot chassis (two red plates, standoffs, four motors
and wheels, no dimensions) and builds it in SolidCraft 0.50.0, 10 runs per arm:

| Per run | Classic tools | Code Mode only | Both, with a hint | Both, no hint (3 runs) |
| --- | ---: | ---: | ---: | ---: |
| Cost | $0.59 | $0.26 (-55 %) | $0.34 (-42 %) | $0.43 (-27 %) |
| Turns | 17.8 | 3.3 | 8.5 | 12.7 |
| Tool calls | 16.8 | 2.3 | 7.5 | 11.7 |
| Failed calls | 1.1 | 0.3 | 0.2 | 1.0 |
| Input tokens (cache included) | 662k | 69k | 304k | 451k |
| Output tokens | 26k | 17k | 18k | 21k |
| Duration | 260 s | 174 s | 207 s | 218 s |

"Both" shows the agent SolidCraft's classic tools and Code Mode's, as a user who installs the plugin has
them; "with a hint" adds the paragraph of [Tell your agent to use it](#tell-your-agent-to-use-it). In both,
the agent built the part with `codemode.run` and used the classic tools to look (screenshots) and to check
(`inspect.interference`). Without the hint it searched the command list more and cost more.

All 33 parts (40 to 60 bodies) look alike and close to the photo: plates with their holes and slots,
standoffs, motors, wheels, colours. This was judged by eye on renders from the same view, not scored.
Costs are what Claude Code reports. The tool is [bench/try_image.py](bench/try_image.py) (see
[bench/README.md](bench/README.md)); the photo and the run folders are not in the repository.

### The scx tasks

On the 23 tasks of the scx benchmark, with Claude Haiku 5.5 in Claude Code (3 runs per task, 69 runs
per arm, SolidCraft 0.49.1), against SolidCraft's 27 classic MCP tools:

| Per run | Classic tools | Code Mode plugin | Change |
| --- | ---: | ---: | ---: |
| Runs passing | 69 / 69 | 69 / 69 | |
| Tool calls | 5.2 | 1.4 | -72 % |
| Input tokens (cache included) | 136k | 18k | -87 % |
| Output tokens | 3.1k | 1.1k | -64 % |
| Cost | 0.6 ¢ | 0.1 ¢ | -78 % |
| Wall time | 25 s | 10 s | -58 % |

Edits to an existing design gained the most: 14.3 calls and 79 s per run with the classic tools,
3.2 calls and 19 s with the plugin. The check is scx's: every expected body within 0.1 % of its
volume and 0.05 mm of its bounding box, nothing extra.

With Claude Code's tool search on, so that the classic tools are deferred as usual, the change is
the same: 69/69 in both arms, 6.3 calls against 1.3, 0.9 ¢ against 0.2 ¢ per run (-78 %). Tool
search made both arms a little dearer; it did not help the classic tools.

Limits: both arms pass everything, so this measures the cost of the same work, not what the model
can do; one model only. The costs are at Haiku 5.5's list price and are not comparable in cents with scx's published
numbers (see [bench/](bench/README.md)).

These measurements (2026-11-25 and 2026-11-26) were made when the plugin was named Script and its
commands were `script.run`, `script.new` and `script.design`. The rename to Code Mode changed only
the names, not the code that runs; the benchmark has not been run again under the new names.

## Tools

| Tool | What it does |
| --- | --- |
| `codemode.run {code}` | Runs a JavaScript script in the open design, as one undo step. |
| `codemode.new {name?}` | Replaces the open design with a new, empty one. Undo brings the old design back. |
| `codemode.design {}` | Lists the bodies and parts of the design. It changes nothing. |

The vocabulary is a JavaScript port of scx v15.1. Options are passed as an object instead of
Python's named arguments. The full text that the agent sees is in
[tools/run_description.txt](tools/run_description.txt): the vocabulary written as TypeScript
declarations. Against the older prose version, the same benchmark gave fewer failed calls (2 against 11
in 69 runs) and 13 % lower cost.

`box`, `cylinder`, `cone`, `sphere`, `hole`, `sketch` (with `rect`, `rect_center`, `circle`, `slot`,
`polygon`, `poly`, `extrude`, `revolve`), `loft`, `fillet`, `chamfer`, `hollow`, `shell`, `combine`,
`move`, `remove`, `rename`, `color` (a name such as `red`, `brass`, or `#rrggbb`; also `{color}` on `box`, `cylinder`, `extrude`...), `part`, `measure`, `bodies`, `edges`, `faces`, `help(id)` for a command's
parameters, `help()` for the list of command ids, and `cmd(id, params)` for any other allowed SolidCraft command.

Example:

```js
box(60, 40, 8, {name: 'Plate'});
for (const [x, y] of [[8, 8], [52, 8], [8, 32], [52, 32]]) hole([x, y, 8], 6);
```

Reply:

```text
+ Plate: vol 18295.2213  bbox [0,0,0]..[60,40,8]  faces 10
bodies now: 1, total volume 18295.221
```

## Limits

- **All or nothing.** If anything fails (a JavaScript error or a SolidCraft command), the whole
  script is undone, even when the script catches the error. The host already rolls back the call
  when a command fails, so the plugin uses the same rule for every error. The message gives the
  line, and the agent sends the fixed script again.
- At most 128 SolidCraft commands can be listed in the manifest. `cmd()` can call only those
  ([tools/commands.txt](tools/commands.txt), 128 today: the list is full, so adding one means taking one out).
- `codemode.run` is declared a long job (`"job": true`, SolidCraft 0.50.0): a script may make up to 1,048,576 host calls
  (an ordinary command entry gets 256, and each `box`, `hole`, `fillet`... is at least one) and run for up to 10 minutes
  (30 s otherwise). A running script shows as a row "Code Mode: Run" in the operations panel, with the command and script
  line it is on, and can be cancelled there: a cancelled run leaves the design and the undo history as they were.
  `codemode.new` and `codemode.design` are short and are not jobs.
- No image: the plugin cannot take a screenshot. Use SolidCraft's own `screenshot` tool.
- `codemode.design` is declared as an edit entry because SolidCraft classes `component.list` as an
  edit command. It does not create an undo step.
- `Date.now` is fixed at 0 and `Math.random` is deterministic: the component has no clock and no
  random source.
- The package is 3.6 MB (1.1 MB zipped). A call takes about 80 to 450 ms.

## Install

Download `codemode.zip` from the [releases](https://github.com/foah/solidcraft-code-mode/releases) (or build it,
see below), then install it with SolidCraft's `plugin.install` command, for example through the MCP `execute` tool:

```json
{"command": "plugin.install",
 "params": {"path": "D:/path/to/codemode.zip", "replace": true,
            "approve": {"command_groups": ["file"], "folders": [], "memory_mib": 128}}}
```

Install from the `.zip`: installing from a folder is refused. The tools then show up in the MCP
server as `codemode.run`, `codemode.new` and `codemode.design`.

In the app, the Model tab shows one "Code Mode" button with a menu (run, new, design). The plugin requires
SolidCraft 0.50.0 or later.

The `file` command group is for `file.new` only: the manifest lists no other `file` command and
asks for no folder, so the plugin cannot read or write any file.

To try it without changing your real installation, run SolidCraft with `LOCALAPPDATA` pointed at
another folder. The test tools here use `appdata/`.

### Connect Claude Code

[probe/mcp-claude.json](probe/mcp-claude.json) is an example MCP config for Claude Code: it starts
`solidcraft-cli mcp --headless`. Replace `C:\path\to\your\models` with the folder the model may
read and write, install the plugin in each session (see above), and pass the file with `--mcp-config`.

## Tell your agent to use it

Installing the plugin adds three tools; it does not change SolidCraft's own MCP instructions, which
still describe the classic tools. An agent that sees both may keep to the classic tools. Say it in your
prompt, or once in your agent's instructions file (`CLAUDE.md`, `AGENTS.md`, a system prompt):

```text
To build or change a SolidCraft design, use the codemode.run tool: write one JavaScript script per
step, with the vocabulary given in the description of its code field. Use SolidCraft's other tools
only to look at the result (screenshot) or for a command that the script vocabulary does not cover.
```

The image benchmark's `hybrid` arm gives the agent every tool and a paragraph like this one
([bench/hybrid_instructions.txt](bench/hybrid_instructions.txt)): the agent then built every part with
`codemode.run` and used the classic tools only to look and to check. Without the paragraph (3 runs), the
agent still found `codemode.run` and built with it, but searched the command list more: about 25 % dearer.

## Build

You need:

- Rust 1.95 or later, with the `wasm32-unknown-unknown` target;
- [wasm-tools](https://github.com/bytecodealliance/wasm-tools) (the build looks for it in `tools/bin/`);
- Python 3;
- `solidcraft-cli`.

```sh
tools/build.sh
```

This builds the Wasm module, turns it into a component, writes `codemode/plugin.json` and the test
cases, runs `solidcraft-cli plugin check`, and packs `codemode.zip`.

Two settings matter for a component with no WASI imports:

- `getrandom` uses its `custom` backend (`codemode-src/.cargo/config.toml`).
- Boa is built without default features and gets a fixed clock.

## Test

```sh
solidcraft-cli plugin test codemode            # 32 cases, volumes worked out by hand
python -I tools/probe.py --install CALLS.json  # real MCP calls through solidcraft-cli mcp --headless
```

`CALLS.json` is a list of `[tool, {args}]` pairs. See `probe/` for examples.

## Layout

| Path | Contents |
| --- | --- |
| `codemode-src/` | The Rust crate: the Boa host (`src/lib.rs`) and the vocabulary (`src/prelude.js`). |
| `codemode/` | The plugin package: `plugin.json`, `codemode.wasm`, `icons/`, `tests/`. |
| `icons/` | The source of the plugin's icon (`codemode.svg`), copied into the package by `tools/build.sh`. |
| `tools/` | The build, the manifest and test generators, and the MCP probe. |
| `probe/` | Example MCP calls for `tools/probe.py`, and an example MCP config for Claude Code. |
| [bench/](bench/README.md) | The benchmark against SolidCraft's classic MCP tools. |
| `.github/` | CI (build, `plugin check`, `plugin test`) and the release workflow. |
| [ROADMAP.md](ROADMAP.md) | What works and what comes next. |
| [CHANGELOG.md](CHANGELOG.md) | What changed in each release. |

## Credits

- The idea of giving an agent one tool that runs code instead of many tools, and the name "Code Mode", come from
  Cloudflare ("Code Mode: the better way to use MCP", 2025) and Anthropic ("Code execution with MCP", 2025).
- The vocabulary and the reply format come from scx, by dudedagger42, in the SolidCraft repository
  (`docs/scx-hybrid`, MIT OR Apache-2.0).
- The design of the script host (one native function, a JS shim, JSON in both directions) follows
  CamCraft's script host (`crates/app/src/script/mod.rs`, Apache-2.0).
- [Boa](https://github.com/boa-dev/boa) (MIT OR Unlicense).

## Licence

MIT OR Apache-2.0, like SolidCraft: see [LICENSE-MIT](LICENSE-MIT) and [LICENSE-APACHE](LICENSE-APACHE).
The licences of what is compiled into `codemode.wasm` are in [THIRD-PARTY-LICENSES.txt](THIRD-PARTY-LICENSES.txt).
