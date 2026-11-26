"""Install codemode/ into the isolated appdata and call MCP tools: probe.py CALLS.json
CALLS.json: [[tool, {args}], ...]. Prints each reply's text (truncated) and its time."""
import json, os, subprocess, sys, time

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# SOLIDCRAFT_CLI overrides the CLI; the Windows install is the default when it exists, else `solidcraft-cli` on PATH.
DEFAULT_CLI = r"C:\Program Files\SolidCraft\solidcraft-cli.exe"
CLI = os.environ.get("SOLIDCRAFT_CLI") or (DEFAULT_CLI if os.path.exists(DEFAULT_CLI) else "solidcraft-cli")
# CODEMODE_APPDATA picks another isolated folder (to try a second SolidCraft version without sharing its data).
env = dict(os.environ, LOCALAPPDATA=os.environ.get("CODEMODE_APPDATA") or os.path.join(HERE, "appdata"))
p = subprocess.Popen([CLI, "mcp", "--headless", "--allow-path", HERE, "--allow-path", env["LOCALAPPDATA"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                     stderr=subprocess.DEVNULL, env=env, text=True, encoding="utf-8")
n = 0
def rpc(method, params=None):
    global n
    n += 1
    p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": n, "method": method, "params": params or {}}) + "\n"); p.stdin.flush()
    while True:
        m = json.loads(p.stdout.readline())
        if m.get("id") == n:
            return m
def call(name, args):
    t = time.perf_counter()
    r = rpc("tools/call", {"name": name, "arguments": args})
    res = r.get("result") or {"content": [{"type": "text", "text": json.dumps(r.get("error"))}], "isError": True}
    text = "\n".join(c.get("text", "") for c in res.get("content", []) if c.get("type") == "text") if isinstance(res, dict) else str(res)
    return text, res.get("isError") if isinstance(res, dict) else True, (time.perf_counter() - t) * 1000

rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "probe", "version": "0"}})
p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n"); p.stdin.flush()
if "--install" in sys.argv:
    pkg = os.path.join(HERE, "codemode.zip")
    print(call("execute", {"command": "plugin.install", "params": {"path": pkg, "replace": True, "approve": {"command_groups": ["file"], "folders": [], "memory_mib": 128}}})[0][:600])
tools = rpc("tools/list")["result"]["tools"]
if "--schema" in sys.argv:
    print(json.dumps([t for t in tools if t["name"].startswith("codemode.")], indent=1)[:6000])
calls = [a for a in sys.argv[1:] if not a.startswith("--")][0]
for name, args in json.load(open(calls, encoding="utf-8")):
    text, err, ms = call(name, args)
    print(f"--- {name} {json.dumps(args)[:120]}  [{ms:.0f} ms{' ERROR' if err else ''}]\n{text[:1500]}")
p.stdin.close(); p.terminate()
