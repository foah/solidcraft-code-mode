"""A stand-in for `claude -p`, to test run.py end to end for free: run.py --claude bench/fake_claude.py

It reads the prompt on stdin, finds the task whose spec it contains, starts the MCP server from
--mcp-config as Claude Code would, and plays a fixed answer: in the codemode arm, refs/TASK.js
through codemode.run (so the run should pass); in the plain arm, one `measure` call (so a new-part
task should fail). It prints a JSON result shaped like claude's, with a cost of 0.

With `--input-format stream-json` (bench/try_image.py) it reads user message lines instead, checks
that one holds an image block (base64, a media type) and a text block, then plays a box through
codemode.run (codemode arm) or one `measure` (plain arm) and, with `--output-format stream-json`,
prints stream events ending in a `result` event shaped like claude's (cost 0.0123 so a report shows it).
"""
import json, os, subprocess, sys

B = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[1:]
if "--version" in argv:
    print("fake-claude 0")
    sys.exit(0)
cfg = json.load(open(argv[argv.index("--mcp-config") + 1], encoding="utf-8"))["mcpServers"]["sc"]
stream_in = "--input-format" in argv and argv[argv.index("--input-format") + 1] == "stream-json"
stream_out = "--output-format" in argv and argv[argv.index("--output-format") + 1] == "stream-json"
image_info = None
if stream_in:
    prompt = ""
    for line in sys.stdin:
        if not line.strip():
            continue
        m = json.loads(line)
        assert m.get("type") == "user" and m["message"]["role"] == "user", "not a user message line"
        blocks = m["message"]["content"]
        imgs = [b for b in blocks if b.get("type") == "image"]
        texts = [b for b in blocks if b.get("type") == "text"]
        assert len(imgs) == 1 and len(texts) == 1, f"expected one image and one text block, got {[b.get('type') for b in blocks]}"
        src = imgs[0]["source"]
        assert src["type"] == "base64" and src["media_type"].startswith("image/") and src["data"], "bad image source"
        image_info = f"{src['media_type']}, {len(src['data'])} base64 chars"
        prompt += texts[0]["text"]
else:
    prompt = sys.stdin.read()
task = None
for f in ("simple", "big", "relations", "edit"):
    for k, v in json.load(open(os.path.join(B, "tasks", f + ".json"), encoding="utf-8")).items():
        if v["spec"] in prompt:
            task = k
p = subprocess.Popen([cfg["command"]] + cfg["args"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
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


rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "fake-claude", "version": "0"}})
p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
p.stdin.flush()
tools = [t["name"] for t in rpc("tools/list")["result"]["tools"]]
ref = os.path.join(B, "refs", f"{task}.js")
if "codemode.run" in tools and stream_in:
    rpc("tools/call", {"name": "codemode.run", "arguments": {"code": "box(60, 40, 8, {name: 'plate'});"}})
elif "codemode.run" in tools and os.path.exists(ref):
    rpc("tools/call", {"name": "codemode.run", "arguments": {"code": open(ref, encoding="utf-8").read()}})
else:
    rpc("tools/call", {"name": "measure", "arguments": {}})
# A tool of the other arm: the proxy must refuse it (logged as "refused").
rpc("tools/call", {"name": "measure" if "codemode.run" in tools else "codemode.design", "arguments": {}})
p.stdin.close()
p.wait(timeout=60)
if stream_out:
    def use(name, i):
        return {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": "fake step"}, {"type": "tool_use", "id": f"t{i}", "name": "mcp__sc__" + name, "input": {}}]}}
    print(json.dumps({"type": "system", "subtype": "init", "model": "fake", "tools": ["mcp__sc__" + t for t in tools]}), flush=True)
    print(json.dumps(use("codemode.run" if "codemode.run" in tools else "measure", 1)), flush=True)
    result = {"type": "result", "subtype": "success", "is_error": False, "num_turns": 3, "duration_ms": 1234,
              "total_cost_usd": 0.0123, "result": f"fake answer; image {image_info}; tools {len(tools)}",
              "usage": {"input_tokens": 10, "cache_read_input_tokens": 200, "cache_creation_input_tokens": 300, "output_tokens": 40}}
    print(json.dumps(result), flush=True)
    sys.exit(0)
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "num_turns": 3, "duration_ms": 1,
                  "total_cost_usd": 0, "result": f"fake answer for {task}; tools {len(tools)}",
                  "usage": {"input_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0, "output_tokens": 0}}))
