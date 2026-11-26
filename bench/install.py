"""Make a clean, isolated SolidCraft appdata folder with the Code Mode plugin installed.

    install.py DIR [--zip codemode.zip]

DIR is emptied first. Both arms use such a folder: the plain arm simply does not see the plugin's
tools (the proxy hides them), and the setup of the edit tasks runs through codemode.run.
"""
import argparse, json, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ap = argparse.ArgumentParser()
ap.add_argument("dir")
ap.add_argument("--zip", default=os.path.join(HERE, "codemode.zip"))
DEFAULT_CLI = r"C:\Program Files\SolidCraft\solidcraft-cli.exe"
ap.add_argument("--cli", default=os.environ.get("SOLIDCRAFT_CLI") or os.environ.get("SC_CLI")
                or (DEFAULT_CLI if os.path.exists(DEFAULT_CLI) else "solidcraft-cli"))
a = ap.parse_args()

d = os.path.abspath(a.dir)
if os.path.exists(d):
    if not os.path.basename(d).startswith("appdata"):
        sys.exit(f"refusing to empty {d}: the folder name must start with 'appdata'")
    shutil.rmtree(d)
os.makedirs(d)
p = subprocess.Popen([a.cli, "mcp", "--headless", "--allow-path", os.path.dirname(os.path.abspath(a.zip))], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                     stderr=subprocess.DEVNULL, env=dict(os.environ, LOCALAPPDATA=d), text=True, encoding="utf-8")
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


rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "install", "version": "0"}})
p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
p.stdin.flush()
r = rpc("tools/call", {"name": "execute", "arguments": {"command": "plugin.install", "params": {
    "path": os.path.abspath(a.zip), "replace": True,
    "approve": {"command_groups": ["file"], "folders": [], "memory_mib": 128}}}})
res = r.get("result") or {}
print("\n".join(c.get("text", "") for c in res.get("content", []))[:400])
names = sorted(t["name"] for t in rpc("tools/list")["result"]["tools"] if t["name"].startswith("codemode"))
print("plugin tools:", names)
p.stdin.close()
p.terminate()
sys.exit(0 if names == ["codemode.design", "codemode.new", "codemode.run"] else 1)
