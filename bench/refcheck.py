"""Check the bench itself, without any model: run a reference solution (refs/TASK.js) through the
proxy with a fake MCP client, then check the final design. Costs nothing.

    refcheck.py [TASK ...]        (default: every task that has a refs/TASK.js)

It proves that each task can pass under the installed SolidCraft (the expected values were worked
out on SolidCraft 0.40), that the proxy logs and snapshots, and that the checker accepts a right
answer. A wrong answer is checked too: the reference without its last line must fail.
"""
import json, os, subprocess, sys, tempfile

B = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, B)
from check import check  # noqa: E402

TASKS = {}
for f in ("simple", "big", "relations", "edit"):
    for k, v in json.load(open(os.path.join(B, "tasks", f + ".json"), encoding="utf-8")).items():
        TASKS[k] = v


def drive(arm, setup, calls, tmp):
    log, final = os.path.join(tmp, "log.jsonl"), os.path.join(tmp, "final.json")
    for f in (log, final):
        if os.path.exists(f):
            os.remove(f)
    cmd = [sys.executable, "-I", os.path.join(B, "proxy.py"), "--arm", arm, "--appdata", os.path.join(B, "appdata-ref"),
           "--log", log, "--final", final]
    if setup:
        cmd += ["--setup", os.path.join(B, "setup_rack.js")]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
    n = 0

    def rpc(method, params=None):
        nonlocal n
        n += 1
        p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": n, "method": method, "params": params or {}}) + "\n")
        p.stdin.flush()
        while True:
            m = json.loads(p.stdout.readline())
            if m.get("id") == n:
                return m

    rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "refcheck", "version": "0"}})
    tools = [t["name"] for t in rpc("tools/list")["result"]["tools"]]
    texts = []
    for name, args in calls:
        r = rpc("tools/call", {"name": name, "arguments": args})
        res = r.get("result") or {}
        texts.append(("ERROR " if res.get("isError") else "") + "\n".join(c.get("text", "") for c in res.get("content", [])))
    p.stdin.close()
    p.wait(timeout=120)
    events = [json.loads(l) for l in open(log, encoding="utf-8")]
    return tools, texts, events, json.load(open(final, encoding="utf-8"))


def main():
    names = sys.argv[1:] or sorted(f[:-3] for f in os.listdir(os.path.join(B, "refs")) if f.endswith(".js"))
    tmp = tempfile.mkdtemp(prefix="refcheck-", dir=B)
    bad = 0
    for name in names:
        task = TASKS[name]
        code = open(os.path.join(B, "refs", name + ".js"), encoding="utf-8").read().strip()
        setup = bool(task.get("setup"))
        tools, texts, events, final = drive("codemode", setup, [["codemode.run", {"code": code}]], tmp)
        v = check(task, final)
        su = [e for e in events if e["event"] == "setup"]
        if su and su[0]["is_error"]:
            print(f"{name}: SETUP FAILED\n{su[0]['reply'][:800]}")
            bad += 1
            continue
        if not v["pass"]:
            bad += 1
            print(f"{name}: FAIL {json.dumps(v)}\n  reply: {texts[0][:1500]}")
            continue
        # The checker must also refuse a wrong answer: drop the last line of the reference.
        short = "\n".join(code.splitlines()[:-1])
        _, texts2, _, final2 = drive("codemode", setup, [["codemode.run", {"code": short}]], tmp) if short else (0, 0, 0, {})
        neg = check(task, final2)["pass"] if short else False
        print(f"{name}: pass ({v['matched']}/{v['expected']} bodies){'  BUT the shortened script passes too' if neg else ''}")
        bad += neg
    print("all good" if not bad else f"{bad} problem(s)")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
