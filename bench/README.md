# Benchmark

Compares the Code Mode plugin with SolidCraft's own MCP tools on the 23 tasks of the scx benchmark
(`docs/scx-hybrid/tasks` in SolidCraft, copied into [tasks/](tasks) from commit `71bace072`,
MIT OR Apache-2.0). Same model, same tasks, same checker, same client; only the tools change.

**Running it costs money.** Only `--dry-run`, `refcheck.py` and `fake_claude.py` are free (`try_image.py`: see "Trying an image by hand").

**Names.** The measurements of 2026-11-25 and 2026-11-26 were made when the commands were named
`script.run`, `script.new` and `script.design`, and the arms `script` and `script-prose`; the rename to
`codemode.*` and the arms `codemode` and `codemode-prose` changed only the names. The result folders
(`results*/`, kept locally and not tracked) still use the old arm names, and the benchmark has not been
run again under the new ones.

## Arms

| Arm | Tools the model sees | Server instructions |
| --- | --- | --- |
| `plain` | SolidCraft's MCP tools (27 under 0.49.1), not the plugin's | SolidCraft's own |
| `codemode` | `codemode.run`, `codemode.new`, `codemode.design` only | [codemode_instructions.txt](codemode_instructions.txt) |
| `codemode-prose` | as `codemode`, with the older prose description of `code` (`codemode-prose.zip`, [tools/build_prose.sh](../tools/build_prose.sh)) | as `codemode` |

Until 2026-11-26 the arm then called `script` had the prose description; since then the `codemode` arm has the TypeScript
declarations (in `results-dts/` that one is called `script-dts`).

All arms talk to the same `solidcraft-cli mcp --headless` with the plugin installed, through
[proxy.py](proxy.py). A headless session forgets the plugin's grants when it ends, so the proxy
installs the plugin again (with `approve`) at the start of every run; before 2026-11-26 it did not,
and `script.new` (now `codemode.new`) was refused in every bench run. The proxy hides the other arm's tools and refuses calls to them. SolidCraft's
instructions tell the model to use its classic tools, so the codemode arm gets a short text of its
own, as scx had.

## How a run goes

1. [run.py](run.py) writes an MCP config that starts the proxy, then runs `claude -p` with the
   task's prompt on stdin. It turns off the built-in tools, skills and session saving, and allows
   only the `sc` server.
2. The proxy starts SolidCraft, runs [setup_rack.js](setup_rack.js) first for the three edit tasks
   (the model does not pay for it), and logs every tool call.
3. After every call, the proxy measures the design and writes `final.json`.
4. [check.py](check.py) compares the final design with the task's expected bodies:
   - every expected body must match a different body, with its volume within 0.1 % and its
     bounding box within 0.05 mm;
   - no other body may be left;
   - names are not compared.
5. [report.py](report.py) makes the tables. It counts only the (task, rep) pairs that both arms
   have finished.

## Commands

```sh
python -I bench/install.py bench/appdata-ref          # isolated appdata with the plugin
python -I bench/refcheck.py                           # free: every refs/*.js passes, a cut one fails
python -I bench/run.py --claude bench/fake_claude.py --budget 1 --tasks plate,edit_move --reps 1 --out bench/results-fake
python -I bench/run.py --dry-run --budget 1           # free: prints the commands
python -I bench/run.py --budget 50 --jobs 2           # PAID: the whole benchmark
python -I bench/report.py --tasks
```

- `--budget` (dollars) is required. No new run starts once the runs in `--out` have cost that much.
- `--run-budget` caps each run (`--max-budget-usd`, 3 dollars by default).
- A run that has a `verdict.json` is skipped, so you can stop the command and start it again.
- `--builtin-tools ToolSearch` keeps Claude Code's tool search, so MCP tools are deferred as usual
  (the default `""` loads them all up front).
- A run without a result from `claude`, whose setup failed (the rack script can pass the plugins'
  30 s limit when two runs share the machine), or whose `final.json` is not from the last call (a
  failed snapshot), gets an `invalid.json` and is run again next time.
- `replay.py RUN_DIR OUT_DIR` plays a run's logged calls again without the model (free) and checks
  the result. Use it when a verdict is in doubt because of the bench.

## Trying an image by hand

[try_image.py](try_image.py) gives the model a picture of a part ("reproduce this") with the plain arm or the
codemode arm, in the SolidCraft app that is open, so you can watch it, and reports the cost. **Each run costs money**
(`--budget`, 2 dollars by default, is `--max-budget-usd`); `--dry-run`, `--check` and `--report` are free.

1. Open a new, empty design in the SolidCraft app. The Code Mode plugin must be installed and turned on
   there, and Preferences > Assistant > Agents through MCP > "Let AI agents connect" on.
2. `python -I bench/try_image.py --check` (free, read-only): both arms' tools are in `tools/list`, the other arm's are
   hidden and refused, the open design is empty. The run does the same test first and stops with a message if it fails.
3. `python -I bench/try_image.py --arm plain --image part.png --label part` and watch the app.
   Look at the result; `bench/results-image/part/plain-1/final.png` is a screenshot taken after the run.
4. New empty design again (the run left its part in the open one), then
   `python -I bench/try_image.py --arm codemode --image part.png --label part`; look.
5. `python -I bench/try_image.py --report`: one table per label with cost, turns, tool calls, tokens, duration, bodies and
   volume of every run, the average per arm and the change in percent (codemode against plain).

Options: `--model` (claude-sonnet-5-5 by default), `--budget`, `--label` (the folder; default the image's name),
`--headless` (an isolated headless session as the bench uses it, plugin reinstalled, instead of the app),
`--extra "--effort medium"` (more claude flags), `--shot-view iso` (the final screenshot from a named view; bridged this
moves the app's viewport), `--allow-nonempty`. The prompt is [image_prompt.txt](image_prompt.txt): edit it freely, it is
the same for every arm.

A third arm, `hybrid`, shows every tool (SolidCraft's and `codemode.*`, as a user who installed the plugin has them),
with SolidCraft's own server instructions followed by [hybrid_instructions.txt](hybrid_instructions.txt). A fourth arm, `hybrid-bare`, shows the same tools with SolidCraft's instructions alone.
For a series, `--reps N` runs an arm N times in a row and `--stop-at DOLLARS` starts no run once the label's finished runs
(all arms) cost that much. In `--headless` mode each arm has its own appdata folder (`appdata-image-<arm>`), so one
process per arm can run at the same time, for example:
`python -I bench/try_image.py --headless --arm hybrid --image part.png --label part-10 --reps 10 --stop-at 18.5`.
A run killed before claude's result counts 0 dollars there (its cost is unknown).

How it differs from the bench:

- The proxy runs with `--app`: `solidcraft-cli mcp` without `--headless` and without the isolated `LOCALAPPDATA`, so it
  bridges to the open app. It does not reinstall the plugin and runs no setup script; it only measures after each call
  (`measure`, read-only) and takes the final screenshot. Tool hiding, the codemode instructions and the call log are the same.
- The model gets the image as an image content block, not through a file tool: one `stream-json` user message
  (image base64, then the prompt text) on stdin of `claude -p --input-format stream-json --output-format stream-json --verbose`,
  closed after that. Cost, turns, duration and usage come from the `result` event; the whole stream is kept in `stream.jsonl`.
- `claude` runs in an empty temporary folder, outside any git repository, so no `git status` snapshot is added to the
  context. The account's email address still is; the flags and environment of `run.py` apply otherwise.
- The tools the model sees in the plain arm are all of SolidCraft's, `new_design`, `open` and `quit_app` included: a run
  that calls `new_design` or `codemode.new` replaces the open design, and the model can save, export or close things like any SolidCraft
  client. Keep nothing you care about unsaved in the open design.
- The result is not scored against a reference: you judge it, from the app and `final.png`. Two runs of one arm differ.

Run folders are in `bench/results-image/<label>/<arm>-<n>/` (not tracked): `summary.json` (arm, model, cost, turns, calls,
tokens, duration, error, final bodies, volume and bounding box), `stream.jsonl`, `log.jsonl`, `final.json`, `final.png`,
`message.jsonl` (the exact stdin), `command.txt`, `preflight.*`.

## Costs

The cost is what `claude` reports. It matches Haiku 5.5's list price: 0.10 dollars per million
input tokens, 0.50 per million output, 0.01 per million cache reads and 0.20 per million cache
writes (Claude Code writes the cache for one hour). Recomputed run by run from the token counts, the
full benchmark comes to 0.50 dollars against 0.525 reported.

scx's published costs (45.7 and 18.6 cents per task) cannot be recomputed from its token counts at
that price: they come to about 1.7 dollars per million input tokens. Its setup also differed
(SolidCraft 0.30.1, 21 tools, a "Thinking:" report, tool search on). Compare changes in percent and
token counts, not cents.

## Choices to know

- The prompt has no "Thinking:" report. scx dropped it on the 5.5 models because it tripped a
  safety filter.
- The prompt says that the open design is new and empty. This keeps the model from checking first,
  as scx v9 saw. The edit tasks use their spec as it is.
- `--tools ""` turns off all built-in tools, ToolSearch included: MCP tools are loaded up front, not
  deferred (checked on Claude Code 2.1.330).
- The user's `CLAUDE.md` and a parent folder's `AGENTS.md` reach the model by default, so the runner
  sets `CLAUDE_CODE_DISABLE_CLAUDE_MDS` and `CLAUDE_CODE_DISABLE_AUTO_MEMORY` (checked on 2.1.330).
  `--safe-mode` is not usable: it also drops the MCP server. The account's email address and a git
  status snapshot still reach the model, the same in both arms.
