"""Run the benchmark: each task, in each arm, REPS times, with Claude Code (`claude -p`).

    run.py [--arms plain,codemode] [--tasks all|SET|TASK,...] [--reps 3] [--model claude-haiku-5-5]
           [--budget 50] [--run-budget 3] [--jobs 1] [--out bench/results] [--dry-run]

THIS COSTS MONEY (except --dry-run). Every run's cost is what `claude -p` reports (total_cost_usd).
--budget stops launching new runs once the runs already in --out have cost that much (dollars);
--run-budget is passed to claude as --max-budget-usd for each run.

A run is results/<arm>/<task>-r<rep>/: mcp.json, prompt.txt, claude.json (claude's JSON output),
log.jsonl (every tool call, from the proxy), final.json (the design after the last call) and
verdict.json (the check plus the numbers). A run with a verdict.json is not run again, so the
command can be stopped and started again. Runs go rep by rep, task by task, both arms side by
side, so a stopped benchmark still compares the arms on the same tasks.
"""
import argparse, json, os, shutil, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor

B = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(B)
sys.path.insert(0, B)
from check import check  # noqa: E402

SETS = ["simple", "big", "relations", "edit"]
# proxy: which tools the model sees. zip: the plugin package installed in that arm's appdata.
ARMS = {
    "plain": {"proxy": "plain", "zip": "codemode.zip", "instructions": None},
    "codemode": {"proxy": "codemode", "zip": "codemode.zip", "instructions": "codemode_instructions.txt"},
    # The same plugin with the older prose description of `code` (tools/build_prose.sh). Until
    # 2026-11-26 "script" (now "codemode") was this prose one; results-dts/ calls the declarations "script-dts".
    "codemode-prose": {"proxy": "codemode", "zip": "codemode-prose.zip", "instructions": "codemode_instructions.txt"},
    # Every tool (SolidCraft's and codemode.*), SolidCraft's own instructions followed by a short paragraph on Code Mode.
    "hybrid": {"proxy": "hybrid", "zip": "codemode.zip", "instructions": None, "append": "hybrid_instructions.txt"},
    # The same tools with SolidCraft's instructions alone: what a user gets who installs the plugin and says nothing.
    "hybrid-bare": {"proxy": "hybrid", "zip": "codemode.zip", "instructions": None},
}
PROMPT_NEW = ("Build this part in SolidCraft, in the design that is open (it is new and empty).\n\n{spec}\n\n"
              "When the part is done, answer with one short line.")
PROMPT_EDIT = "{spec}\n\nWhen it is done, answer with one short line."
CLAUDE_FLAGS = ["--output-format", "json", "--strict-mcp-config", "--tools", "", "--disable-slash-commands",
                "--no-session-persistence", "--allowedTools", "mcp__sc"]


def load_tasks():
    tasks = {}
    for s in SETS:
        for k, v in json.load(open(os.path.join(B, "tasks", s + ".json"), encoding="utf-8")).items():
            tasks[k] = dict(v, set=s)
    return tasks


def pick(tasks, spec):
    if spec == "all":
        return list(tasks)
    out = []
    for w in spec.split(","):
        out += [k for k, v in tasks.items() if v["set"] == w] if w in SETS else [w]
    bad = [k for k in out if k not in tasks]
    if bad:
        sys.exit(f"unknown task(s): {bad}")
    return out


def spent(out):
    total = 0.0
    for dp, _, fs in os.walk(out):
        if "claude.json" in fs:
            try:
                total += json.load(open(os.path.join(dp, "claude.json"), encoding="utf-8")).get("total_cost_usd") or 0
            except ValueError:
                pass
    return total


def summarize(run_dir, task, meta):
    events = []
    if os.path.exists(os.path.join(run_dir, "log.jsonl")):
        events = [json.loads(l) for l in open(os.path.join(run_dir, "log.jsonl"), encoding="utf-8") if l.strip()]
    calls = [e for e in events if e["event"] == "call"]
    setup = [e for e in events if e["event"] == "setup"]
    try:
        cj = json.load(open(os.path.join(run_dir, "claude.json"), encoding="utf-8"))
    except (OSError, ValueError):
        cj = {}
    u = cj.get("usage") or {}
    try:
        final = json.load(open(os.path.join(run_dir, "final.json"), encoding="utf-8"))
        verdict = check(task, final)
        after = final.get("after_call")
    except (OSError, ValueError):
        verdict, after = {"pass": False, "error": "no final.json"}, None
    # The proxy measures after every call; an older final.json means a snapshot failed, so the
    # check would judge an earlier state of the design.
    stale = after is not None and after != len(calls)
    return dict(meta, **verdict, stale_final=stale, setup_ok=(not setup) or not setup[0]["is_error"],
                calls=len(calls), call_errors=sum(c["is_error"] for c in calls),
                refused=sum(e["event"] == "refused" for e in events),
                tools_used={t: sum(c["tool"] == t for c in calls) for t in sorted({c["tool"] for c in calls})},
                reply_chars=sum(c["reply_chars"] for c in calls), final_after_call=after,
                cost=cj.get("total_cost_usd"), turns=cj.get("num_turns"), duration_ms=cj.get("duration_ms"),
                claude_error=cj.get("is_error"), claude_subtype=cj.get("subtype"),
                input_tokens=u.get("input_tokens"), cache_read=u.get("cache_read_input_tokens"),
                cache_write=u.get("cache_creation_input_tokens"), output_tokens=u.get("output_tokens"),
                answer=(cj.get("result") or "")[:500])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", default="plain,codemode")
    ap.add_argument("--tasks", default="all")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--budget", type=float, required=True, help="dollars; no new run once this much is spent")
    ap.add_argument("--run-budget", type=float, default=3.0)
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--timeout", type=int, default=1200, help="seconds per run")
    ap.add_argument("--out", default=os.path.join(B, "results"))
    ap.add_argument("--claude", default=shutil.which("claude") or "claude")
    ap.add_argument("--extra", default="", help="more claude flags, space separated (e.g. --safe-mode)")
    ap.add_argument("--builtin-tools", default="", help='claude --tools value: "" for none, "ToolSearch" to defer MCP tools')
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    a.out = os.path.abspath(a.out)
    flags = list(CLAUDE_FLAGS)
    flags[flags.index("--tools") + 1] = a.builtin_tools
    claude = [sys.executable, "-I", os.path.abspath(a.claude)] if a.claude.endswith(".py") else [a.claude]  # .py: fake_claude.py

    tasks = load_tasks()
    names = pick(tasks, a.tasks)
    arms = a.arms.split(",")
    for arm in arms:
        if arm not in ARMS:
            sys.exit(f"unknown arm {arm}; known: {list(ARMS)}")
    jobs = [(rep, t, arm) for rep in range(1, a.reps + 1) for t in names for arm in arms]
    todo = [j for j in jobs if not os.path.exists(os.path.join(a.out, j[2], f"{j[1]}-r{j[0]}", "verdict.json"))]
    print(f"{len(jobs)} runs, {len(todo)} to do; spent so far ${spent(a.out):.2f} of ${a.budget:.2f}")

    version = subprocess.run(claude + ["--version"], capture_output=True, text=True).stdout.strip()
    lock, stop = threading.Lock(), threading.Event()
    free = list(range(1, a.jobs + 1))  # worker slots, each with its own appdata folders

    def appdata(slot, arm):
        d = os.path.join(B, f"appdata-{slot}-{os.path.splitext(ARMS[arm]['zip'])[0]}")
        if not os.path.exists(os.path.join(d, ".installed")) and not a.dry_run:
            r = subprocess.run([sys.executable, "-I", os.path.join(B, "install.py"), d, "--zip",
                                os.path.join(ROOT, ARMS[arm]["zip"])], capture_output=True, text=True)
            if r.returncode:
                raise RuntimeError(f"install into {d} failed:\n{r.stdout}\n{r.stderr}")
            open(os.path.join(d, ".installed"), "w").close()
        return d

    def one(job):
        rep, name, arm = job
        if stop.is_set():
            return
        with lock:
            if spent(a.out) >= a.budget:
                if not stop.is_set():
                    print(f"budget reached (${a.budget:.2f}): no new runs")
                stop.set()
                return
            slot = free.pop(0)
        try:
            task, cfg = tasks[name], ARMS[arm]
            d = os.path.join(a.out, arm, f"{name}-r{rep}")
            if os.path.exists(d):
                shutil.rmtree(d)  # an unfinished run starts again from nothing
            os.makedirs(d)
            proxy = [sys.executable, "-I", os.path.join(B, "proxy.py"), "--arm", cfg["proxy"],
                     "--appdata", appdata(slot, arm), "--log", os.path.join(d, "log.jsonl"),
                     "--final", os.path.join(d, "final.json"), "--zip", os.path.join(ROOT, cfg["zip"])]
            if task.get("setup"):
                proxy += ["--setup", os.path.join(B, "setup_rack.js")]
            if cfg["instructions"]:
                proxy += ["--instructions", os.path.join(B, cfg["instructions"])]
            if cfg.get("append"):
                proxy += ["--append-instructions", os.path.join(B, cfg["append"])]
            json.dump({"mcpServers": {"sc": {"command": proxy[0], "args": proxy[1:]}}},
                      open(os.path.join(d, "mcp.json"), "w", encoding="utf-8"), indent=1)
            prompt = (PROMPT_EDIT if task.get("edit") else PROMPT_NEW).format(spec=task["spec"])
            open(os.path.join(d, "prompt.txt"), "w", encoding="utf-8").write(prompt)
            cmd = claude + ["-p", "--model", a.model, "--mcp-config", os.path.join(d, "mcp.json"),
                   "--max-budget-usd", str(a.run_budget)] + flags + a.extra.split()
            meta = {"arm": arm, "task": name, "set": task["set"], "rep": rep, "model": a.model, "claude": version,
                    "flags": flags + a.extra.split()}
            if a.dry_run:
                print(f"[dry] {arm} {name} r{rep}: prompt {len(prompt)} chars on stdin; {' '.join(repr(c) if c == '' else c for c in cmd)}")
                return
            t = time.time()
            # No CLAUDE.md, AGENTS.md or memory in the model's context (--safe-mode would also drop the MCP server).
            env = dict(os.environ, MCP_TIMEOUT="120000", CLAUDE_CODE_DISABLE_CLAUDE_MDS="1",
                       CLAUDE_CODE_DISABLE_AUTO_MEMORY="1")
            try:
                r = subprocess.run(cmd, input=prompt, cwd=d, capture_output=True, text=True, encoding="utf-8", timeout=a.timeout, env=env)
                open(os.path.join(d, "claude.json"), "w", encoding="utf-8").write(r.stdout)
                open(os.path.join(d, "claude.stderr"), "w", encoding="utf-8").write(r.stderr)
                meta["timed_out"] = False
            except subprocess.TimeoutExpired:
                meta["timed_out"] = True
            meta["wall_s"] = round(time.time() - t, 1)
            v = summarize(d, task, meta)
            if v["cost"] is None or v["stale_final"] or not v["setup_ok"]:  # keep the files, run it again next time
                json.dump(v, open(os.path.join(d, "invalid.json"), "w", encoding="utf-8"), indent=1)
                why = ("no result from claude" if v["cost"] is None else "the setup failed" if not v["setup_ok"]
                       else f"final.json is from call {v['final_after_call']}")
                with lock:
                    print(f"{arm:7} {name:12} r{rep}  INVALID ({why}; see {d})", flush=True)
                return
            json.dump(v, open(os.path.join(d, "verdict.json"), "w", encoding="utf-8"), indent=1)
            with lock:
                print(f"{arm:7} {name:12} r{rep}  {'PASS' if v['pass'] else 'fail'}  calls {v['calls']:2}  "
                      f"${(v['cost'] or 0):.3f}  {v['wall_s']:.0f} s   total ${spent(a.out):.2f}", flush=True)
        finally:
            with lock:
                free.append(slot)

    with ThreadPoolExecutor(max_workers=a.jobs) as ex:
        list(ex.map(one, todo))
    print(f"done; spent ${spent(a.out):.2f}")


if __name__ == "__main__":
    main()
