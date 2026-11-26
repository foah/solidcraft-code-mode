"""MCP stdio proxy between the client (Claude Code) and `solidcraft-cli mcp --headless`.

    proxy.py --arm plain|codemode|hybrid --appdata DIR --log FILE.jsonl --final FILE.json
             [--setup FILE.js] [--instructions FILE.txt | --append-instructions FILE.txt] [--zip PLUGIN.zip] [--cli PATH]
    proxy.py --arm plain|codemode|hybrid --app --log FILE.jsonl --final FILE.json
             [--instructions FILE.txt | --append-instructions FILE.txt] [--shot FILE.png] [--shot-view VIEW] [--cli PATH]

Arms: plain shows SolidCraft's tools without codemode.*; codemode shows only codemode.*; hybrid shows
all of them (as a user who installed the plugin gets them).

- Default (headless): starts `solidcraft-cli mcp --headless` on an isolated LOCALAPPDATA (--appdata).
- --app: starts `solidcraft-cli mcp` WITHOUT --headless and without an isolated LOCALAPPDATA, so it
  bridges to the SolidCraft desktop app that is running (the owner watches the model there). The app
  already has the plugin with its grants, so --zip (reinstall) and --setup (a script) are refused:
  the proxy changes nothing in the app by itself, it only measures (`measure`, read-only).
- --shot FILE.png: when the client closes stdin, also saves a `screenshot` of the design to FILE.png.
  (The client may kill the proxy right after closing stdin, so bench/try_image.py also checks the file.)
- Starts the SolidCraft server itself, initializes it and runs the setup script (through
  codemode.run) before the client connects, so the model never sees or pays for the setup.
- Answers the client's `initialize` from that handshake, with the arm's instructions.
- Shows the client only the arm's tools (tools/list) and refuses calls to the others.
- Logs every tool call (arguments, reply, time) to the log, one JSON object per line.
- After every tool call, measures the design and writes it to the final file: the checker reads
  the last one. The client may kill this process at the end, so nothing is left for exit time.
"""
import argparse, json, os, queue, shutil, subprocess, sys, threading, time

CODEMODE_TOOLS = ["codemode.run", "codemode.new", "codemode.design"]
DEFAULT_CLI = r"C:\Program Files\SolidCraft\solidcraft-cli.exe"

ap = argparse.ArgumentParser()
ap.add_argument("--arm", choices=["plain", "codemode", "hybrid"], required=True)
ap.add_argument("--appdata", help="isolated LOCALAPPDATA of the headless session (required without --app)")
ap.add_argument("--app", action="store_true", help="bridge to the running SolidCraft app instead of a headless session")
ap.add_argument("--shot", help="save a screenshot of the design to this PNG when the client closes stdin")
ap.add_argument("--shot-view", help="view of that screenshot (iso, top, ...); bridged, SolidCraft moves the app's viewport there first. "
                "Default: a model render with the camera as it is")
ap.add_argument("--log", required=True)
ap.add_argument("--final", required=True)
ap.add_argument("--setup")
ap.add_argument("--instructions", help="replace the server's instructions with this file")
ap.add_argument("--append-instructions", help="add this file after the server's own instructions")
ap.add_argument("--zip", help="plugin package to install again, with its grants, in this session")
ap.add_argument("--cli", default=os.environ.get("SOLIDCRAFT_CLI") or os.environ.get("SC_CLI")
                or (DEFAULT_CLI if os.path.exists(DEFAULT_CLI) else "solidcraft-cli"))
a = ap.parse_args()
if a.app and (a.zip or a.setup):
    ap.error("--app leaves the running app alone: no --zip (reinstall) and no --setup")
if not a.app and not a.appdata:
    ap.error("--appdata is required unless --app is given")

T0 = time.perf_counter()
log_lock, out_lock = threading.Lock(), threading.Lock()
logf = open(a.log, "a", encoding="utf-8")


def log(event, **kw):
    with log_lock:
        logf.write(json.dumps(dict(t=round(time.perf_counter() - T0, 3), event=event, **kw)) + "\n")
        logf.flush()


if a.app:
    env = dict(os.environ)
    srv_args = [a.cli, "mcp"]
else:
    env = dict(os.environ, LOCALAPPDATA=os.path.abspath(a.appdata))
    srv_args = [a.cli, "mcp", "--headless"]
if a.zip:
    # A headless session forgets the plugin's grants when it ends (0.49.1: plugin.grants is empty in
    # the next session), so codemode.new (file.new, `file` group) is refused unless the plugin is
    # installed again with its approve object in this session. The package is copied into a folder
    # of its own; that folder and the plugins folder (replace writes there) are added to the
    # agent's folders.
    pkg_dir = os.path.join(os.path.abspath(a.appdata), "pkg")
    os.makedirs(pkg_dir, exist_ok=True)
    pkg = os.path.join(pkg_dir, os.path.basename(a.zip))
    shutil.copyfile(a.zip, pkg)
    srv_args += ["--allow-path", pkg_dir, "--allow-path", os.path.join(os.path.abspath(a.appdata), "SolidCraft", "plugins")]
srv = subprocess.Popen(srv_args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                       stderr=open(a.log + ".stderr", "wb"), env=env)
cin = sys.stdin.buffer
cout = sys.stdout.buffer


def to_server(msg):
    srv.stdin.write((json.dumps(msg) + "\n").encode("utf-8"))
    srv.stdin.flush()


def to_client(msg):
    with out_lock:
        cout.write((json.dumps(msg) + "\n").encode("utf-8"))
        cout.flush()


own_waiters, own_lock, own_n = {}, threading.Lock(), [0]
pending = {}            # client request id -> dict(method, tool, args, t)
snapshots = queue.Queue()
calls_done = [0]
allowed = set()


def own(method, params=None, timeout=120):
    """A request of the proxy's own (string ids 'px-N'); the client never sees it."""
    with own_lock:
        own_n[0] += 1
        rid = f"px-{own_n[0]}"
        ev = threading.Event()
        own_waiters[rid] = [ev, None]
    to_server({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
    if not ev.wait(timeout):
        raise TimeoutError(f"{method} took over {timeout} s")
    return own_waiters.pop(rid)[1]


def reply_text(res):
    if not isinstance(res, dict):
        return json.dumps(res)
    return "\n".join(c.get("text", "") for c in res.get("content", []) if c.get("type") == "text")


def reader():
    for line in srv.stdout:
        try:
            msg = json.loads(line)
        except ValueError:
            log("bad_server_line", line=line[:500].decode("utf-8", "replace"))
            continue
        rid = msg.get("id")
        if isinstance(rid, str) and rid in own_waiters:
            own_waiters[rid][1] = msg
            own_waiters[rid][0].set()
            continue
        req = pending.pop(rid, None) if "method" not in msg else None
        if req and req["method"] == "tools/list" and "result" in msg:
            msg["result"]["tools"] = [t for t in msg["result"].get("tools", []) if t["name"] in allowed]
        if req and req["method"] == "tools/call":
            res = msg.get("result") or {"isError": True, "content": [{"type": "text", "text": json.dumps(msg.get("error"))}]}
            text = reply_text(res)
            calls_done[0] += 1
            log("call", n=calls_done[0], tool=req["tool"], args=req["args"], is_error=bool(res.get("isError")),
                reply_chars=len(text), ms=round((time.perf_counter() - req["t"]) * 1000), reply=text)
            to_client(msg)
            snapshots.put(calls_done[0])
            continue
        to_client(msg)
    log("server_closed")


snap_lock, snap_last = threading.Lock(), [-1]


def snapshot(after):
    try:
        m = own("tools/call", {"name": "measure", "arguments": {}})
        # Only the first JSON value: while something is selected, SolidCraft adds a
        # "[Selected in SolidCraft right now: ...]" note after it.
        data = json.JSONDecoder().raw_decode(reply_text(m.get("result")).lstrip())[0]
    except Exception as e:  # keep the last good snapshot; say why this one failed
        log("snapshot_error", after=after, error=str(e))
        return
    with snap_lock:  # the snapshot thread and the final snapshot may both write
        if after < snap_last[0]:
            return
        snap_last[0] = after
        tmp = f"{a.final}.{threading.get_ident()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"after_call": after, "measure": data}, f)
        for i in range(20):  # Windows: a scanner may hold the file for a moment
            try:
                os.replace(tmp, a.final)
                return
            except PermissionError:
                time.sleep(0.05 * (i + 1))
        log("snapshot_error", after=after, error="could not replace " + a.final)


def snapshotter():
    while True:
        n = snapshots.get()
        while not snapshots.empty():  # only the latest state matters
            n = snapshots.get()
        try:
            snapshot(n)
        except Exception:
            import traceback
            log("snapshot_crash", after=n, error=traceback.format_exc())


threading.Thread(target=reader, daemon=True).start()

# Our own handshake, before the client's.
init = own("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                          "clientInfo": {"name": "bench-proxy", "version": "1"}})["result"]
to_server({"jsonrpc": "2.0", "method": "notifications/initialized"})
if a.instructions:
    with open(a.instructions, encoding="utf-8") as f:
        init["instructions"] = f.read().strip()
if a.append_instructions:
    with open(a.append_instructions, encoding="utf-8") as f:
        init["instructions"] = (init.get("instructions", "").rstrip() + "\n\n" + f.read().strip()).strip()
if a.zip:
    t = time.perf_counter()
    r = own("tools/call", {"name": "execute", "arguments": {"command": "plugin.install", "params": {
        "path": pkg, "replace": True, "approve": {"command_groups": ["file"], "folders": [], "memory_mib": 128}}}})
    res = r.get("result") or {"isError": True}
    log("install", is_error=bool(res.get("isError")), ms=round((time.perf_counter() - t) * 1000),
        reply=reply_text(res)[:300])
    if res.get("isError"):
        log("fatal", error="plugin.install failed: " + reply_text(res)[:500])
        sys.exit(2)
tools = own("tools/list")["result"]["tools"]
names = [t["name"] for t in tools]
if a.arm in ("codemode", "hybrid"):
    missing = set(CODEMODE_TOOLS) - set(names)
    if missing:
        log("fatal", error=f"plugin tools missing: {sorted(missing)}; is the plugin installed in {a.appdata}?")
        sys.exit(2)
    allowed = set(CODEMODE_TOOLS) if a.arm == "codemode" else set(names)
else:
    allowed = {n for n in names if not n.startswith("codemode")}
shown = [t for t in tools if t["name"] in allowed]
log("start", arm=a.arm, mode="app" if a.app else "headless", server=init.get("serverInfo"), tools=sorted(allowed), schema_chars=len(json.dumps(shown)),
    instructions_chars=len(init.get("instructions", "")))

if a.setup:
    with open(a.setup, encoding="utf-8") as f:
        code = f.read()
    t = time.perf_counter()
    r = own("tools/call", {"name": "codemode.run", "arguments": {"code": code}}, timeout=300)
    res = r.get("result") or {"isError": True}
    log("setup", is_error=bool(res.get("isError")), ms=round((time.perf_counter() - t) * 1000), reply=reply_text(res))
snapshot(0)
threading.Thread(target=snapshotter, daemon=True).start()

for line in cin:
    try:
        msg = json.loads(line)
    except ValueError:
        continue
    method, rid = msg.get("method"), msg.get("id")
    if method == "initialize":
        to_client({"jsonrpc": "2.0", "id": rid, "result": init})
        log("client", info=(msg.get("params") or {}).get("clientInfo"))
        continue
    if method == "notifications/initialized":
        continue
    if method == "tools/call":
        p = msg.get("params") or {}
        tool, args = p.get("name"), p.get("arguments")
        if tool not in allowed:
            log("refused", tool=tool, args=args)
            to_client({"jsonrpc": "2.0", "id": rid, "result": {"isError": True, "content": [
                {"type": "text", "text": f"unknown tool {tool}"}]}})
            continue
        pending[rid] = {"method": method, "tool": tool, "args": args, "t": time.perf_counter()}
    elif rid is not None and method:
        pending[rid] = {"method": method}
    to_server(msg)

# The client closed stdin: wait briefly for open calls, take a last snapshot, stop the server.
deadline = time.time() + 30
while any(v["method"] == "tools/call" for v in pending.values()) and time.time() < deadline:
    time.sleep(0.1)
snapshot(calls_done[0])  # fast; first, the client may kill this process any moment now
shot_ok = None
if a.shot:
    try:
        t = time.perf_counter()
        r = own("tools/call", {"name": "screenshot", "arguments": dict({"source": "model"}, **({"view": a.shot_view} if a.shot_view else {}))}, timeout=60)
        imgs = [c for c in (r.get("result") or {}).get("content", []) if c.get("type") == "image"]
        if imgs:
            import base64
            with open(a.shot, "wb") as f:
                f.write(base64.b64decode(imgs[0]["data"]))
        shot_ok = bool(imgs)
        log("shot", ok=shot_ok, ms=round((time.perf_counter() - t) * 1000), reply=reply_text(r.get("result"))[:300])
    except Exception as e:
        log("shot", ok=False, error=str(e))
log("end", calls=calls_done[0])
logf.flush()
srv.terminate()
os._exit(0)  # daemon threads may still wait on the server
