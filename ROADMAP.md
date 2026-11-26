# Roadmap

The short version. What changed in each release is in [CHANGELOG.md](CHANGELOG.md); the measurements are in the
[README](README.md#measured) and [bench/](bench/README.md).

## Works today (0.1.0)

- Boa 0.21 runs in a Wasm component with no WASI import, and SolidCraft's `plugin check` accepts it.
- `codemode.run`, `codemode.new` and `codemode.design` work through SolidCraft's MCP server, in the app and with
  `solidcraft-cli mcp --headless`. `codemode.new` calls `file.new` (the `file` group, with no folder) and can be undone.
- The scx v15.1 vocabulary is ported to JavaScript, and the reply has the same format as scx's.
- The error messages give the line, with scx's hints (an unquoted body name, a variable from an earlier run).
- `help('command.id')` prints one command's docs through `engine.describe`; `help()` lists the command ids, and an id
  that a script cannot run gets the closest ones.
- The description of `code` is written as TypeScript declarations. It gives the fields and units of `measure`,
  `bodies`, `edges` and `faces`, and three examples that run as test cases. Against the older prose version, the
  benchmark gave 2 failed calls instead of 11 in 69 runs, and 13 % lower cost.
- Claude Code passes the whole description of the `code` field to the model (checked 2026-11-25 with `claude -p`,
  `probe/ask-desc.txt`).
- `color(bodies, 'red')` (a name or `#rrggbb`, also a `color` option on `box`, `cylinder`, `extrude`...) paints bodies
  through `appearance.assign`.
- `codemode.run` is a long job: big scripts (hundreds of commands) run, show their progress in the operations panel
  and can be cancelled.
- 32 `plugin test` cases pass under SolidCraft 0.50.0.

## Next

- A check of the 128 commands a script can call: take out the ones a script cannot use (for example
  `sketch.spline3d`, which needs a 3D sketch), and put in useful ones (for example `solid.dome`, new in SolidCraft
  0.50.0). The method is in [tools/commands.md](tools/commands.md).
- Saved functions: let the user keep reusable script functions between runs, like Anthropic's `skills/` folder or
  Cloudflare's saved snippets. After an error, the agent could then send only the part that changed instead of
  the whole script again.

## Later

- Share the result on [solidcraft#12642](https://github.com/tangency-labs/solidcraft/pull/12642)
  and [CamCraft#3826](https://github.com/NeoTech/Camcraft/issues/3826), which proposes the same
  script mode on its own Boa host.
- A small issue for SolidCraft: `component.list` is classed as an edit command, so a read entry
  cannot list the parts.
- Another one: in headless mode (seen with 0.49.1) the grants given by `plugin.install` (`approve`) are lost
  when the session ends, although the error message says they are kept for later sessions.

## Not planned

- A Python interpreter: the plugin stays on JavaScript (Boa).
- Screenshots from the plugin: a plugin has no image. SolidCraft's `screenshot` tool is still there.
- Keeping the steps before an error: SolidCraft undoes the whole call when a command fails.
