"""Try "reproduce this image of a part" by hand, with (codemode), without (plain) or beside (hybrid) the plugin.

    try_image.py --arm plain|codemode|hybrid --image PATH [--model claude-sonnet-5-5] [--budget 2.0]
                 [--label NAME] [--headless] [--reps N] [--stop-at DOLLARS] [--dry-run] [--check]
    try_image.py --report

Arms: plain = SolidCraft's tools only; codemode = codemode.* only, with bench/codemode_instructions.txt;
hybrid = every tool, SolidCraft's own instructions followed by bench/hybrid_instructions.txt.
hybrid-bare = every tool, SolidCraft's instructions alone (a user who installs the plugin and says nothing).
--reps N runs the arm N times in a row; --stop-at stops before a run once the runs already in the
label's folder (all arms) cost that much. In headless mode each arm has its own appdata folder, so one
process per arm can run at the same time.

THIS COSTS MONEY (except --dry-run, --check and --report). The cost of a run is what `claude -p`
reports (total_cost_usd); --budget is passed to claude as --max-budget-usd.

By default the model drives the SolidCraft desktop app that is open (you watch it work): the proxy
(bench/proxy.py --app) starts `solidcraft-cli mcp` without --headless, so it bridges to the app. It
does not reinstall the plugin and runs no setup script: the app already has the plugin, with its
grants. --headless uses an isolated headless session instead (as the bench does, plugin reinstalled).

The image goes to the model as an image content block, in one stream-json user message on stdin:
    claude -p --input-format stream-json --output-format stream-json --verbose ...
The other flags are the bench's (run.py): only the proxy's MCP server, no built-in tools, no
skills, no session saved, no CLAUDE.md or memory. The prompt is bench/image_prompt.txt.

Each run goes to bench/results-image/<label or image name>/<arm>-<n>/ (not tracked by git):
  message.jsonl (what claude gets on stdin, image included), prompt.txt, mcp.json, command.txt,
  stream.jsonl (claude's whole output), claude.stderr, log.jsonl (every tool call, from the proxy),
  final.json (the design measured after the last call), final.png (a screenshot of the result),
  preflight.* (the check before the model starts), summary.json.

Before the model starts, a connection test through the proxy checks that the arm's tools are in the
server's tools/list, that the other arm's tools are hidden and refused, and that the open design
is empty. --check does only that test (read-only), for both arms unless --arm is given.
"""
import argparse, base64, json, os, queue, re, shutil, subprocess, sys, tempfile, threading, time

B = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(B)
sys.path.insert(0, B)
from run import ARMS, CLAUDE_FLAGS  # noqa: E402  (same arms and flags as the benchmark)

RESULTS = os.path.join(B, "results-image")
PROMPT_FILE = os.path.join(B, "image_prompt.txt")
MEDIA = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # the API refuses a larger image
PLAIN_NEEDED = {"batch", "execute", "measure", "inspect_design", "screenshot"}  # SolidCraft's classic tools
CODEMODE_TOOLS = {"codemode.run", "codemode.new", "codemode.design"}
IMAGE_ARMS = ("plain", "codemode", "hybrid", "hybrid-bare")
DEFAULT_CLI = r"C:\Program Files\SolidCraft\solidcraft-cli.exe"
CLI = (os.environ.get("SOLIDCRAFT_CLI") or os.environ.get("SC_CLI")
       or (DEFAULT_CLI if os.path.exists(DEFAULT_CLI) else "solidcraft-cli"))


# ---------------------------------------------------------------- a minimal MCP client over stdio

class Mcp:
    def __init__(self, cmd, stderr_path, env=None):
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=open(stderr_path, "wb"), env=env)
        self.q, self.n = queue.Queue(), 0
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.p.stdout:
            self.q.put(line)
        self.q.put(None)

    def _send(self, msg):
        self.p.stdin.write((json.dumps(msg) + "\n").encode("utf-8"))
        self.p.stdin.flush()

    def notify(self, method):
        self._send({"jsonrpc": "2.0", "method": method})

    def rpc(self, method, params=None, timeout=120):
        self.n += 1
        self._send({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}})
        end = time.time() + timeout
        while True:
            try:
                line = self.q.get(timeout=max(0.1, end - time.time()))
            except queue.Empty:
                raise TimeoutError(f"{method}: no answer in {timeout} s")
            if line is None:
                raise EOFError("the server closed the connection")
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if m.get("id") == self.n:
                return m
            if time.time() > end:
                raise TimeoutError(f"{method}: no answer in {timeout} s")

    def hello(self):
        r = self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                    "clientInfo": {"name": "try-image", "version": "1"}})
        self.notify("notifications/initialized")
        return r

    def close(self, wait=45):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=wait)
        except Exception:
            kill_tree(self.p)


def kill_tree(p):
    if p.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
    else:
        p.kill()


def reply_text(res):
    if not isinstance(res, dict):
        return json.dumps(res)
    return "\n".join(c.get("text", "") for c in res.get("content", []) if c.get("type") == "text")


def log_events(path):
    if not os.path.exists(path):
        return []
    out = []
    for line in open(path, encoding="utf-8", errors="replace"):
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


# ---------------------------------------------------------------- the proxy and the checks before a run

def appdata_dir(arm):
    """Headless only: an isolated appdata with the plugin installed (bench/install.py), as run.py does."""
    zip_path = os.path.join(ROOT, ARMS[arm]["zip"])
    if not os.path.exists(zip_path):
        sys.exit(f"{zip_path} is missing: run tools/build.sh first")
    d = os.path.join(B, "appdata-image-" + arm)  # one per arm: arms may run at the same time
    if not os.path.exists(os.path.join(d, ".installed")):
        print(f"installing the plugin into {d} (headless session) ...", flush=True)
        r = subprocess.run([sys.executable, "-I", os.path.join(B, "install.py"), d, "--zip", zip_path],
                           capture_output=True, text=True)
        if r.returncode:
            sys.exit(f"install into {d} failed:\n{r.stdout}\n{r.stderr}")
        open(os.path.join(d, ".installed"), "w").close()
    return d


def proxy_cmd(arm, headless, appdata, log, final, shot=None, shot_view=None):
    cfg = ARMS[arm]
    cmd = [sys.executable, "-I", os.path.join(B, "proxy.py"), "--arm", cfg["proxy"], "--log", log, "--final", final,
           "--cli", CLI]
    if headless:
        cmd += ["--appdata", appdata, "--zip", os.path.join(ROOT, cfg["zip"])]
    else:
        cmd += ["--app"]  # bridge to the running app: no reinstall, no setup script
    if cfg["instructions"]:
        cmd += ["--instructions", os.path.join(B, cfg["instructions"])]
    if cfg.get("append"):
        cmd += ["--append-instructions", os.path.join(B, cfg["append"])]
    if shot:
        cmd += ["--shot", shot]
        if shot_view:
            cmd += ["--shot-view", shot_view]
    return cmd


def design_summary(final_path):
    """Bodies, volume and bounding box from the proxy's final.json (the `measure` reply)."""
    try:
        m = json.load(open(final_path, encoding="utf-8"))["measure"]
    except (OSError, ValueError, KeyError):
        return None
    bodies = m.get("bodies") or []
    lo, hi = [None] * 3, [None] * 3
    for b in bodies:
        bb = b.get("bbox") or {}
        for i in range(3):
            if bb.get("min"):
                lo[i] = bb["min"][i] if lo[i] is None else min(lo[i], bb["min"][i])
                hi[i] = bb["max"][i] if hi[i] is None else max(hi[i], bb["max"][i])
    vol = (m.get("total") or {}).get("volume_mm3")
    return {"bodies": m.get("body_count", len(bodies)), "volume_mm3": round(abs(vol), 2) if vol is not None else None,
            "bbox_min": lo if bodies else None, "bbox_max": hi if bodies else None,
            "list": [{"name": b.get("name"), "volume_mm3": round(b.get("volume_mm3") or 0, 2), "bbox": b.get("bbox")}
                     for b in bodies]}


def preflight(arm, headless, appdata, d, allow_nonempty):
    """Starts the proxy as a client would and checks it. Returns (problems, info); no problem means go."""
    log, final = os.path.join(d, "preflight.jsonl"), os.path.join(d, "preflight-final.json")
    for f in (log, final):
        if os.path.exists(f):
            os.remove(f)
    problems, info = [], {"arm": arm, "mode": "headless" if headless else "app"}
    c = Mcp(proxy_cmd(arm, headless, appdata, log, final), os.path.join(d, "preflight.stderr"))
    try:
        try:
            c.hello()
            tools = c.rpc("tools/list")["result"]["tools"]
        except (EOFError, TimeoutError) as e:
            fatal = [ev.get("error") for ev in log_events(log) if ev["event"] == "fatal"]
            why = fatal[0] if fatal else str(e)
            problems.append(f"the proxy did not start: {why}")
            if not headless and any("plugin tools missing" in str(x) for x in fatal):
                problems.append("is the Code Mode plugin installed and turned on in the SolidCraft app (plugins panel)?")
            return problems, info
        names = [t["name"] for t in tools]
        info["tools"] = names
        plugin = next((t.get("plugin") for t in tools if t["name"] == "codemode.run"), None)
        info["plugin"] = plugin
        if arm == "codemode":
            missing = sorted(CODEMODE_TOOLS - set(names))
            if missing:
                problems.append(f"codemode tools missing from tools/list: {missing}")
            if set(names) - CODEMODE_TOOLS:
                problems.append(f"tool hiding failed: the codemode arm sees {sorted(set(names) - CODEMODE_TOOLS)}")
            hidden = "measure"
        elif ARMS[arm]["proxy"] == "hybrid":
            missing = sorted((CODEMODE_TOOLS | PLAIN_NEEDED) - set(names))
            if missing:
                problems.append(f"tools missing from tools/list: {missing}")
            hidden = None  # nothing is hidden
        else:
            missing = sorted(PLAIN_NEEDED - set(names))
            if missing:
                problems.append(f"SolidCraft's classic tools missing from tools/list: {missing}")
            if any(n.startswith("codemode") for n in names):
                problems.append("tool hiding failed: the plain arm sees codemode.* tools")
            hidden = "codemode.design"
        if hidden:
            r = c.rpc("tools/call", {"name": hidden, "arguments": {}}, timeout=30)["result"]
            if not (r.get("isError") and "unknown tool" in reply_text(r)):
                problems.append(f"the proxy did not refuse the other arm's tool {hidden}: {reply_text(r)[:200]}")
            info["hidden_call_refused"] = bool(r.get("isError"))
        else:
            info["hidden_call_refused"] = "n/a (hybrid hides nothing)"
    except Exception as e:
        problems.append(f"connection test failed: {type(e).__name__}: {e}")
    finally:
        c.close()
    design = design_summary(final)
    info["design_before"] = design
    if design is None:
        err = [ev.get("error") for ev in log_events(log) if ev["event"] == "snapshot_error"]
        problems.append("SolidCraft did not answer `measure`" + (f" ({str(err[0])[:300]})" if err else "") +
                        (": is the app open, with Preferences > Assistant > Agents through MCP > Let AI agents connect on?"
                         if not headless else ""))
    elif design["bodies"] and not allow_nonempty:
        problems.append(f"the open design is not empty ({design['bodies']} bodies, {design['volume_mm3']} mm3): "
                        "open a new empty design first (or pass --allow-nonempty)")
    json.dump(info, open(os.path.join(d, "preflight.json"), "w", encoding="utf-8"), indent=1)
    return problems, info


def app_screenshot(path, view=None):
    """Bridged only: the design is still in the app, so a connection of our own can take the picture."""
    d = tempfile.mkdtemp(prefix="try-image-")
    c = Mcp([CLI, "mcp"], os.path.join(d, "stderr"))
    try:
        c.hello()
        r = c.rpc("tools/call", {"name": "screenshot",
                                 "arguments": dict({"source": "model"}, **({"view": view} if view else {}))}, timeout=60)
        imgs = [x for x in (r.get("result") or {}).get("content", []) if x.get("type") == "image"]
        if not imgs:
            return False
        with open(path, "wb") as f:
            f.write(base64.b64decode(imgs[0]["data"]))
        return True
    except Exception:
        return False
    finally:
        c.close(10)
        shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------- the message and the command line

def build_message(image, prompt):
    ext = os.path.splitext(image)[1].lower()
    if ext not in MEDIA:
        sys.exit(f"unsupported image type {ext!r}: use one of {sorted(MEDIA)}")
    data = open(image, "rb").read()
    if len(data) > MAX_IMAGE_BYTES:
        sys.exit(f"{image} is {len(data) / 1e6:.1f} MB: the API takes at most 5 MB per image; make it smaller")
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "image", "source": {"type": "base64", "media_type": MEDIA[ext], "data": base64.b64encode(data).decode("ascii")}},
        {"type": "text", "text": prompt}]}}


def show_message(msg, n=300):
    """The first n characters of the message line, with the base64 cut."""
    cut = json.loads(json.dumps(msg))
    src = cut["message"]["content"][0]["source"]
    src["data"] = f"<{len(src['data'])} base64 chars>"
    return json.dumps(cut)[:n]


def claude_flags():
    flags = list(CLAUDE_FLAGS)  # the bench's flags, with the stream formats and --verbose (which stream-json output needs)
    flags[flags.index("--output-format") + 1] = "stream-json"
    return flags + ["--input-format", "stream-json", "--verbose"]


def next_run_dir(label, arm):
    base = os.path.join(RESULTS, label)
    n = 1
    if os.path.isdir(base):
        used = [int(m.group(1)) for x in os.listdir(base) if (m := re.fullmatch(re.escape(arm) + r"-(\d+)", x))]
        n = max(used, default=0) + 1
    return os.path.join(base, f"{arm}-{n}"), n


# ---------------------------------------------------------------- one run

def run_claude(cmd, msg_line, d, env, timeout):
    """Runs claude with the message on stdin, shows the progress, keeps the whole stream. Returns the result event."""
    stream = open(os.path.join(d, "stream.jsonl"), "w", encoding="utf-8")
    err = open(os.path.join(d, "claude.stderr"), "wb")
    # An empty folder outside any git repository as working directory: inside the repository, claude would add a
    # long git status to the model's context (the same for both arms, but it costs tokens and says nothing).
    cwd = tempfile.mkdtemp(prefix="try-image-cwd-")
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, cwd=cwd, env=env)
    timed_out = [False]

    def watchdog():
        timed_out[0] = True
        kill_tree(p)
    timer = threading.Timer(timeout, watchdog)
    timer.start()
    try:
        p.stdin.write((msg_line + "\n").encode("utf-8"))
        p.stdin.close()
        result, calls = None, 0
        for raw in p.stdout:
            line = raw.decode("utf-8", errors="replace")
            stream.write(line)
            stream.flush()
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            kind = ev.get("type")
            if kind == "system" and ev.get("subtype") == "init":
                print(f"  claude started: model {ev.get('model')}, {len(ev.get('tools') or [])} tools", flush=True)
            elif kind == "assistant":
                for blk in (ev.get("message") or {}).get("content") or []:
                    if blk.get("type") == "text" and blk.get("text", "").strip():
                        print("  model: " + blk["text"].strip().replace("\n", " ")[:160], flush=True)
                    elif blk.get("type") == "tool_use":
                        calls += 1
                        print(f"  call {calls}: {str(blk.get('name')).replace('mcp__sc__', '')}", flush=True)
            elif kind == "result":
                result = ev
        p.wait()
    except KeyboardInterrupt:
        print("interrupted: stopping claude", flush=True)
        kill_tree(p)
        timed_out[0] = None
    finally:
        timer.cancel()
        stream.close()
        shutil.rmtree(cwd, ignore_errors=True)
    return result, timed_out[0]


def summarize(d, meta, result, timed_out):
    events = log_events(os.path.join(d, "log.jsonl"))
    calls = [e for e in events if e["event"] == "call"]
    u = (result or {}).get("usage") or {}
    design = design_summary(os.path.join(d, "final.json"))
    try:
        after = json.load(open(os.path.join(d, "final.json"), encoding="utf-8")).get("after_call")
    except (OSError, ValueError):
        after = None
    out = dict(meta, cost_usd=(result or {}).get("total_cost_usd"), turns=(result or {}).get("num_turns"),
               tool_calls=len(calls), call_errors=sum(c["is_error"] for c in calls),
               refused=sum(e["event"] == "refused" for e in events),
               tools_used={t: sum(c["tool"] == t for c in calls) for t in sorted({c["tool"] for c in calls})},
               input_tokens=u.get("input_tokens"), cache_read_tokens=u.get("cache_read_input_tokens"),
               cache_write_tokens=u.get("cache_creation_input_tokens"), output_tokens=u.get("output_tokens"),
               duration_ms=(result or {}).get("duration_ms"), is_error=(result or {}).get("is_error"),
               subtype=(result or {}).get("subtype"), timed_out=timed_out,
               error=None if result and not result.get("is_error") else
               ("no result event from claude (killed, crashed or timed out): cost unknown" if not result
                else f"{result.get('subtype')}: {str(result.get('result'))[:300]}"),
               design=design, final_is_stale=after is not None and after != len(calls),
               answer=((result or {}).get("result") or "")[:1500])
    return out


def fmt_summary(s):
    ds = s.get("design") or {}
    lines = [f"arm {s['arm']}  model {s['model']}  mode {s['mode']}  run {s['run']}",
             f"cost       {'$%.4f' % s['cost_usd'] if s['cost_usd'] is not None else 'unknown'}",
             f"turns      {s['turns']}   tool calls {s['tool_calls']} ({s['call_errors']} failed, {s['refused']} refused)",
             f"tokens     input {s['input_tokens']}  cache read {s['cache_read_tokens']}  cache write {s['cache_write_tokens']}"
             f"  output {s['output_tokens']}",
             f"duration   {(s['duration_ms'] or 0) / 1000:.0f} s (claude), {s['wall_s']} s (wall)",
             f"design     {ds.get('bodies')} bodies, volume {ds.get('volume_mm3')} mm3, bbox {ds.get('bbox_min')} .. {ds.get('bbox_max')}",
             f"screenshot {s['screenshot'] or 'none (' + s.get('screenshot_note', '') + ')'}"]
    if s.get("error"):
        lines.append(f"error      {s['error']}")
    if s.get("final_is_stale"):
        lines.append("warning    final.json is older than the last call: the design numbers may be late")
    return "\n".join(lines)


def do_run(a):
    image = os.path.abspath(a.image)
    if not os.path.isfile(image):
        sys.exit(f"no such image: {image}")
    prompt = open(PROMPT_FILE, encoding="utf-8").read().strip()
    msg = build_message(image, prompt)
    msg_line = json.dumps(msg)
    label = re.sub(r"[^A-Za-z0-9._-]+", "_", a.label or os.path.splitext(os.path.basename(image))[0])
    headless = a.headless
    claude = [sys.executable, "-I", os.path.abspath(a.claude)] if a.claude.endswith(".py") else [a.claude]
    flags = claude_flags()

    if a.dry_run:
        d, n = tempfile.mkdtemp(prefix="try-image-dry-"), 0
    else:
        d, n = next_run_dir(label, a.arm)
        os.makedirs(d)
    appdata = appdata_dir(a.arm) if headless and not a.dry_run else os.path.join(B, "appdata-image-codemode")
    proxy = proxy_cmd(a.arm, headless, appdata, os.path.join(d, "log.jsonl"), os.path.join(d, "final.json"),
                      shot=os.path.join(d, "final.png"), shot_view=a.shot_view)
    json.dump({"mcpServers": {"sc": {"command": proxy[0], "args": proxy[1:]}}}, open(os.path.join(d, "mcp.json"), "w", encoding="utf-8"), indent=1)
    cmd = claude + ["-p", "--model", a.model, "--mcp-config", os.path.join(d, "mcp.json"),
                    "--max-budget-usd", str(a.budget)] + flags + a.extra.split()
    open(os.path.join(d, "prompt.txt"), "w", encoding="utf-8").write(prompt)
    open(os.path.join(d, "message.jsonl"), "w", encoding="utf-8").write(msg_line + "\n")
    open(os.path.join(d, "command.txt"), "w", encoding="utf-8").write(
        " ".join(repr(c) if c == "" else c for c in cmd) + "\n  (stdin: message.jsonl, one line, then closed)\n")

    if a.dry_run:
        print(f"[dry] {a.arm} {label}, mode {'headless' if headless else 'app'}, run folder would be {os.path.join(RESULTS, label, a.arm + '-N')}")
        print("[dry] command: " + " ".join(repr(c) if c == "" else c for c in cmd))
        print(f"[dry] proxy:   {' '.join(proxy)}")
        print(f"[dry] stdin: one line of {len(msg_line)} chars, saved in {os.path.join(d, 'message.jsonl')}; first 300 characters:")
        print(show_message(msg))
        print("[dry] nothing was started (--check tests the connection, free).")
        return

    print(f"{a.arm} on {image}\n  folder {d}\n  mode {'headless (isolated session)' if headless else 'the open SolidCraft app'}; "
          f"model {a.model}; budget ${a.budget:.2f}", flush=True)
    problems, info = preflight(a.arm, headless, appdata, d, a.allow_nonempty)
    if problems:
        print("NOT STARTED, the model was not called:")
        for p in problems:
            print("  - " + p)
        shutil.rmtree(d, ignore_errors=True)
        sys.exit(2)
    print(f"  connection test passed ({len(info['tools'])} tools in tools/list"
          f"{', plugin ' + str(info['plugin'].get('version')) if info.get('plugin') else ''}); starting claude (PAID) ...", flush=True)
    version = subprocess.run(claude + ["--version"], capture_output=True, text=True).stdout.strip()
    env = dict(os.environ, MCP_TIMEOUT="120000", CLAUDE_CODE_DISABLE_CLAUDE_MDS="1", CLAUDE_CODE_DISABLE_AUTO_MEMORY="1")
    t = time.time()
    result, timed_out = run_claude(cmd, msg_line, d, env, a.timeout)
    wall = round(time.time() - t, 1)
    # claude may exit before the proxy has taken its last measure and screenshot: wait for its "end".
    end = time.time() + 60
    while time.time() < end and not any(e["event"] == "end" for e in log_events(os.path.join(d, "log.jsonl"))):
        time.sleep(0.5)
    meta = {"arm": a.arm, "model": a.model, "mode": "headless" if headless else "app", "image": image, "label": label,
            "run": n, "budget_usd": a.budget, "claude": version, "plugin": info.get("plugin"), "wall_s": wall,
            "flags": flags + a.extra.split()}
    s = summarize(d, meta, result, timed_out)
    png = os.path.join(d, "final.png")
    note = ""
    if not os.path.exists(png) and not headless:  # the design is still in the app
        if app_screenshot(png, a.shot_view):
            note = "taken after the run through a connection of our own"
        else:
            note = "the app did not give a screenshot"
    elif not os.path.exists(png):
        note = "the headless session was gone before the proxy could take it (see the `shot` event in log.jsonl)"
    s["screenshot"] = "final.png" if os.path.exists(png) else None
    s["screenshot_note"] = note
    json.dump(s, open(os.path.join(d, "summary.json"), "w", encoding="utf-8"), indent=1)
    print("\n" + fmt_summary(s) + f"\nfolder     {d}")
    if s["answer"]:
        print("\nmodel's answer:\n" + s["answer"])


# ---------------------------------------------------------------- --check and --report

def do_check(a):
    d = tempfile.mkdtemp(prefix="try-image-check-")
    bad = 0
    for arm in ([a.arm] if a.arm else list(IMAGE_ARMS)):
        appdata = appdata_dir(arm) if a.headless else os.path.join(B, "appdata-image-codemode")
        problems, info = preflight(arm, a.headless, appdata, d, a.allow_nonempty)
        dsg = info.get("design_before")
        print(f"[{arm}] mode {info['mode']}: {'OK' if not problems else 'PROBLEM'}; {len(info.get('tools') or [])} tools shown: "
              f"{', '.join(info.get('tools') or [])[:230]}")
        print(f"       plugin {info.get('plugin')}; other arm's tool refused: {info.get('hidden_call_refused')}; "
              f"open design: {dsg and dsg['bodies']} bodies, {dsg and dsg['volume_mm3']} mm3")
        for p in problems:
            print("       - " + p)
        bad += bool(problems)
    shutil.rmtree(d, ignore_errors=True)
    sys.exit(1 if bad else 0)


def k(n):
    return f"{n / 1000:.1f}k" if n >= 1000 else str(int(n))


def pct(new, old):
    return f"{(new / old - 1) * 100:+.0f} %" if old else ""


def do_report():
    sys.stdout.reconfigure(encoding="utf-8")
    rows = {}
    if os.path.isdir(RESULTS):
        for label in sorted(os.listdir(RESULTS)):
            for r in sorted(os.listdir(os.path.join(RESULTS, label))):
                f = os.path.join(RESULTS, label, r, "summary.json")
                if os.path.exists(f):
                    rows.setdefault(label, []).append(json.load(open(f, encoding="utf-8")))
    if not rows:
        raise SystemExit("no finished run yet in " + RESULTS)

    def tok_in(s):
        return sum(s.get(k) or 0 for k in ("input_tokens", "cache_read_tokens", "cache_write_tokens"))

    for label, runs in rows.items():
        runs.sort(key=lambda s: (IMAGE_ARMS.index(s["arm"]) if s["arm"] in IMAGE_ARMS else 9, s["run"]))
        print(f"\n### {label}\n")
        print("| arm | run | model | cost | turns | calls | tokens in | tokens out | duration | bodies | volume mm3 | note |")
        print("|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|")
        for s in runs:
            ds = s.get("design") or {}
            cost = f"${s['cost_usd']:.3f}" if s.get("cost_usd") is not None else "?"
            dur = f"{(s.get('duration_ms') or 0) / 1000:.0f} s"
            note = (s.get("error") or "")[:40] + (" (stale)" if s.get("final_is_stale") else "")
            print(f"| {s['arm']} | {s['run']} | {s['model']} | {cost} | {s.get('turns')} | {s['tool_calls']} | "
                  f"{k(tok_in(s))} | {k(s.get('output_tokens') or 0)} | {dur} | {ds.get('bodies')} | "
                  f"{ds.get('volume_mm3')} | {note} |")
        avg = {}
        for arm in IMAGE_ARMS:
            vs = [s for s in runs if s["arm"] == arm and s.get("cost_usd") is not None]
            if vs:
                n = len(vs)
                costs = sorted(s["cost_usd"] for s in vs)
                avg[arm] = dict(n=n, cost=sum(costs) / n, cmin=costs[0], cmax=costs[-1],
                                turns=sum(s.get("turns") or 0 for s in vs) / n,
                                calls=sum(s["tool_calls"] for s in vs) / n,
                                errs=sum(s.get("call_errors") or 0 for s in vs) / n, tin=sum(tok_in(s) for s in vs) / n,
                                tout=sum(s.get("output_tokens") or 0 for s in vs) / n,
                                dur=sum(s.get("duration_ms") or 0 for s in vs) / n / 1000,
                                code=sum(sum(v for t, v in (s.get("tools_used") or {}).items() if t.startswith("codemode"))
                                         for s in vs) / n)
        if avg:
            others = [x for x in avg if x != "plain"] if "plain" in avg else []
            print("\nAverage per run (runs with a cost):\n")
            print("| | " + " | ".join(f"{x} (n={v['n']})" for x, v in avg.items()) +
                  "".join(f" | {x} vs plain" for x in others) + " |")
            print("|---|" + "---:|" * (len(avg) + len(others)))
            items = [("Cost", lambda v: f"${v['cost']:.3f}", "cost"),
                     ("Cost min .. max", lambda v: f"${v['cmin']:.3f} .. ${v['cmax']:.3f}", None),
                     ("Turns", lambda v: f"{v['turns']:.1f}", "turns"),
                     ("Tool calls", lambda v: f"{v['calls']:.1f}", "calls"),
                     ("  of which codemode.*", lambda v: f"{v['code']:.1f}", None),
                     ("Failed calls", lambda v: f"{v['errs']:.1f}", None),
                     ("Tokens in", lambda v: k(v["tin"]), "tin"),
                     ("Tokens out", lambda v: k(v["tout"]), "tout"), ("Duration", lambda v: f"{v['dur']:.0f} s", "dur")]
            for name, f, key in items:
                line = f"| {name} | " + " | ".join(f(v) for v in avg.values())
                line += "".join(" | " + (pct(avg[x][key], avg["plain"][key]) if key else "") for x in others) + " |"
                print(line)
    print("\nCost is what claude reports (total_cost_usd). Tokens in = input + cache read + cache write. "
          "The arms are not scored against a reference: look at final.png in each run folder.")


def main():
    # The model's text may hold characters (such as the diameter sign) that a Windows console code page cannot show.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--arm", choices=list(IMAGE_ARMS))
    ap.add_argument("--reps", type=int, default=1, help="runs of the arm, one after the other")
    ap.add_argument("--stop-at", type=float, help="dollars: start no run once the label's runs (all arms) cost that much")
    ap.add_argument("--image")
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--budget", type=float, default=2.0, help="dollars for this run (claude --max-budget-usd)")
    ap.add_argument("--label", help="folder name under bench/results-image (default: the image's file name)")
    ap.add_argument("--headless", action="store_true", help="isolated headless session instead of the open app")
    ap.add_argument("--shot-view", help="view of the final screenshot (iso, front, ...); bridged, this moves the app's viewport. "
                                        "Default: the camera as it is")
    ap.add_argument("--allow-nonempty", action="store_true", help="do not stop when the open design already has bodies")
    ap.add_argument("--timeout", type=int, default=1800, help="seconds before claude is stopped")
    ap.add_argument("--claude", default=shutil.which("claude") or "claude")
    ap.add_argument("--extra", default="", help="more claude flags, space separated")
    ap.add_argument("--dry-run", action="store_true", help="print the commands and the first 300 characters of the message; start nothing")
    ap.add_argument("--check", action="store_true", help="only the connection test (free, read-only), both arms unless --arm")
    ap.add_argument("--report", action="store_true", help="the table of all runs so far")
    a = ap.parse_args()
    if a.report:
        return do_report()
    if a.check:
        return do_check(a)
    if not a.arm or not a.image:
        ap.error("--arm and --image are required (or --report, or --check)")
    for i in range(1 if a.dry_run else a.reps):
        if a.stop_at is not None:
            spent = label_cost(a)
            if spent >= a.stop_at:
                print(f"stopping before run {i + 1} of {a.reps}: the label's runs cost ${spent:.2f} (--stop-at ${a.stop_at:.2f})")
                return
        if a.reps > 1:
            print(f"\n=== {a.arm}: run {i + 1} of {a.reps} ===", flush=True)
        do_run(a)


def label_cost(a):
    """What the finished runs under this image's label cost so far, all arms together."""
    label = re.sub(r"[^A-Za-z0-9._-]+", "_", a.label or os.path.splitext(os.path.basename(a.image))[0])
    base, total = os.path.join(RESULTS, label), 0.0
    if os.path.isdir(base):
        for r in os.listdir(base):
            try:
                total += json.load(open(os.path.join(base, r, "summary.json"), encoding="utf-8")).get("cost_usd") or 0
            except (OSError, ValueError):
                pass
    return total


if __name__ == "__main__":
    main()
