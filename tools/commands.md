# Choosing the 128 app commands

[commands.txt](commands.txt) lists the SolidCraft commands a script may call. It becomes the
manifest's `runtime.commands` (built by [gen_manifest.py](gen_manifest.py)).

## The limit

SolidCraft accepts at most **128 exact command ids** per plugin (`crates/craft-plugin/src/lib.rs`,
"requires at most 128 exact command names"; no wildcards). SolidCraft 0.50.0 has 930 commands, so
the list is a choice, and it is full: adding a command means taking one out.

## What stays in the list

1. **Commands the vocabulary uses** (`codemode-src/src/prelude.js`): `box`, `hole`, `fillet`,
   `sketch`... call them. Removing one breaks a vocabulary function.
2. **Commands that chain with geometry inside one script**: holes, fillets, patterns, booleans,
   colours. Inside a script they run in the same call and the same undo step as the rest; outside
   it, each one costs a round trip with the model and an undo step of its own.
3. **Commands common in mechanical parts**, even if the benchmark's 23 tasks never use them.
   A count of zero in the benchmark is evidence, not a verdict.

## What goes first

1. **Commands a script cannot use**: their prerequisite is not in the list, so they are always
   refused. Example: `sketch.line3d` needs 3D sketch mode, which `sketch.create3d` turns on, and
   that command is not in the list.
2. **Commands with no effect on the design**: views, panels, tabs, the canvas, the UI.
3. **Rare commands that work as well in a call of their own**: a one-off measure or setting.
   With SolidCraft's classic MCP tools also connected (hybrid use), an agent can still run them
   with `execute` between two scripts.

A command that needs a command group (`file`, `doc`, `app`, `plugin`) asks the user for one more
grant at install: add it only if the vocabulary needs it.

## How to change the list

1. Gather the evidence:
   - which vocabulary functions reach the command (grep the prelude, and `cmd('id')`);
   - how often the benchmark's scripts reach it (`args.code` of `codemode.run` and `script.run`
     calls in `bench/results*/**/log.jsonl`) and how often the classic tools called it
     (the plain arm's calls in the same logs);
   - the reference scripts (`bench/refs/*.js`) and the test cases (`codemode/tests/`) that use it.
2. Edit `commands.txt`, then rebuild (`tools/build.sh`) and check:
   - `python -I tools/gen_manifest.py --check` gives 128 of 128;
   - `plugin test codemode --require-cases` passes;
   - `python -I bench/refcheck.py` passes;
   - a probe call shows that the removed id is refused and the added one works.
3. Document an added command in the vocabulary and in `tools/run_description.txt`, as briefly
   as possible: the agent pays for every character on every call.
4. Record the change in the table below and in the changelog.

## Changes

| Date | Removed | Added | Why |
| --- | --- | --- | --- |
| 2026-11-26 | `sketch.line3d` | `appearance.assign` | `sketch.line3d` could not run (needs `sketch.create3d`, not in the list) and no benchmark script used it. A real test showed that agents need colours; `color()` and the `color` option use `appearance.assign`. |

Next candidate to remove: `sketch.spline3d`, for the same reason as `sketch.line3d`.
