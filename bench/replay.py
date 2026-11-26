"""Play a finished run's tool calls again, without the model, and check the result. Free.

    replay.py RUN_DIR OUT_DIR

Reads RUN_DIR/log.jsonl and RUN_DIR/mcp.json, starts the same proxy (same arm, setup and
instructions) with its log and final file in OUT_DIR, sends the logged calls in the same order,
then checks OUT_DIR/final.json as run.py does. The verdict goes to OUT_DIR/verdict.json, with the
run's own cost and token counts (copied from RUN_DIR/claude.json) and `replayed_from`.

Use it when a run's verdict is in doubt because of the bench (for example a failed snapshot),
not to change a result: the replies must be the same as in the run, and the script says so.
"""
import json, os, shutil, subprocess, sys

B = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, B)
from run import load_tasks, summarize  # noqa: E402

src, out = (os.path.abspath(p) for p in sys.argv[1:3])
if os.path.exists(out):
    sys.exit(f"{out} exists: pick a new folder")
os.makedirs(out)
old = json.load(open(os.path.join(src, "verdict.json"), encoding="utf-8"))
calls = [e for e in (json.loads(l) for l in open(os.path.join(src, "log.jsonl"), encoding="utf-8") if l.strip())
         if e["event"] == "call"]

cfg = json.load(open(os.path.join(src, "mcp.json"), encoding="utf-8"))["mcpServers"]["sc"]
args = list(cfg["args"])
args[args.index("--log") + 1] = os.path.join(out, "log.jsonl")
args[args.index("--final") + 1] = os.path.join(out, "final.json")
p = subprocess.Popen([cfg["command"]] + args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
n = 0


def rpc(method, params=None):
    global n
    n += 1
    p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": n, "method": method, "params": params or {}}) + "\n")
    p.stdin.flush()
    while True:
        m = json.loads(p.stdout.readline())
        if m.get("id") == n:
            return m


def text(res):
    return "\n".join(c.get("text", "") for c in (res or {}).get("content", []) if c.get("type") == "text")


rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "replay", "version": "0"}})
p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
p.stdin.flush()
rpc("tools/list")
same = 0
for c in calls:
    r = rpc("tools/call", {"name": c["tool"], "arguments": c["args"]})
    got = text(r.get("result"))
    if got == c["reply"]:
        same += 1
    else:
        print(f"call {c['n']} ({c['tool']}): reply differs from the run ({len(got)} chars, was {len(c['reply'])})")
p.stdin.close()
p.wait(timeout=60)

shutil.copy(os.path.join(src, "claude.json"), os.path.join(out, "claude.json"))
meta = {k: old[k] for k in ("arm", "task", "set", "rep", "model", "claude", "flags", "timed_out", "wall_s")}
v = summarize(out, load_tasks()[old["task"]], meta)
v["replayed_from"] = src
v["replies_same"] = f"{same}/{len(calls)}"
json.dump(v, open(os.path.join(out, "verdict.json"), "w", encoding="utf-8"), indent=1)
print(f"{v['arm']} {v['task']} r{v['rep']}: {'PASS' if v['pass'] else 'fail'}; replies the same: {same}/{len(calls)};"
      f" final after call {v['final_after_call']} of {v['calls']}; missing {v.get('missing')}, extra {v.get('extra')}")
