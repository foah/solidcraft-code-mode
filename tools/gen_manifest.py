"""Write codemode/plugin.json: the vocabulary's commands plus every modelling command for cmd().

usage: python -I tools/gen_manifest.py [--desc FILE in tools/] [--out DIR] [--drop id ...]
       python -I tools/gen_manifest.py --check        (only check that every id of tools/commands.txt exists; exit 1 if not)
Asks a headless solidcraft-cli for the command catalogue, keeps the modelling prefixes below,
and leaves out ids given with --drop (commands that need a permission group, found by plugin check).
"""
import json, os, subprocess, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# SOLIDCRAFT_CLI overrides the CLI; the Windows install is the default when it exists, else `solidcraft-cli` on PATH.
DEFAULT_CLI = r"C:\Program Files\SolidCraft\solidcraft-cli.exe"
CLI = os.environ.get("SOLIDCRAFT_CLI") or (DEFAULT_CLI if os.path.exists(DEFAULT_CLI) else "solidcraft-cli")
KEEP = ("solid.", "sketch.", "construct.", "component.", "body.", "model.", "inspect.", "parameters.",
        "timeline.", "face.", "surface.", "sheet.", "plastic.", "frame.", "joint.", "occurrence.", "mesh.convert",
        "document.inspect", "engine.describe", "engine.commands")
DROP_PREFIX = ("component.insert_design", "component.paste_from_design", "component.relink", "component.update_links",
               "component.extract", "component.replace_with_link", "component.break_link", "component.links",
               "sketch.insert_", "sketch.export_", "sheet.export_", "timeline.export_script", "parameters.export",
               "parameters.import", "inspect.environment_map")

drop = set(sys.argv[sys.argv.index("--drop") + 1:]) if "--drop" in sys.argv else set()
p = subprocess.Popen([CLI, "mcp", "--headless"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                     stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                     env=dict(os.environ, LOCALAPPDATA=os.environ.get("CODEMODE_APPDATA") or os.path.join(HERE, "appdata")))  # isolated: never the real install's data
def rpc(i, method, params):
    p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params}) + "\n"); p.stdin.flush()
    while True:
        m = json.loads(p.stdout.readline())
        if m.get("id") == i:
            return m
rpc(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "gen", "version": "0"}})
r = rpc(2, "tools/call", {"name": "list_commands", "arguments": {"fields": ["id"]}})
p.terminate()
t = r["result"]["content"][0]["text"]
ids = [c["id"] for c in json.loads(t[t.find("["): t.rfind("]") + 1])]
# The host takes at most 128 exact ids: a curated list (tools/commands.txt), the vocabulary's first.
wanted = open(os.path.join(HERE, "tools", "commands.txt"), encoding="utf-8").read().split()
missing = [w for w in wanted if w not in ids]
if missing:
    print("not in this app:", " ".join(missing))
if "--check" in sys.argv:
    print(f"{len(set(wanted)) - len(missing)} of {len(set(wanted))} commands of tools/commands.txt exist in this app")
    sys.exit(1 if missing else 0)
cmds = sorted(w for w in dict.fromkeys(wanted) if w in ids and w not in drop)
if len(cmds) > 128:
    raise SystemExit(f"{len(cmds)} commands: the host takes at most 128")

def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default
# --desc and --out build the bench's prose variant (tools/build_prose.sh) beside the normal package.
desc = open(os.path.join(HERE, "tools", arg("--desc", "run_description.txt")), encoding="utf-8").read().strip()
OUT = arg("--out", "codemode")
# "min_host_version" is a manifest field since SolidCraft 0.50.0 (0.49.1 refuses it as an unknown field, whatever
# docs/plugins.md says about 0.45.0). 0.50.0 is also the first host with `runtime.ribbon_groups` and the icons used below.
ICON = "icons/codemode.svg"  # package-relative; tools/build.sh copies icons/codemode.svg (repository root) there
manifest = {
    "id": "codemode",
    "name": "Code Mode",
    "version": "0.1.0",
    "min_host_version": "0.50.0",
    "updates": {"github": "foah/solidcraft-code-mode"},
    "description": "Build and edit models with short JavaScript scripts in SolidCraft's own words (box, hole, sketch, fillet, part...). Each reply lists what changed.",
    "capabilities": ["commands@0.2"],
    "runtime": {
        "module": "codemode.wasm",
        "commands": cmds,
        # file.new is in the `file` group; the manifest lists no other file command and no folder.
        "permissions": {"command_groups": ["file"]},
        "entries": [
            # "job": a long job (0.50.0): 1,048,576 host calls instead of 256, 10 minutes instead of deadline_ms, cancellable,
            # a row "Code Mode: Run" in the operations panel. A big script needs far more than 256 commands (each box/hole/fillet is one).
            {"name": "run", "effect": "edit", "job": True,
             "input_schema": {"type": "object", "x-solidcraft-icon": ICON, "required": ["code"], "properties": {
                 "code": {"type": "string", "title": "Script", "description": desc, "default": "box(10, 10, 10)"}}}},
            {"name": "new", "effect": "edit",
             "input_schema": {"type": "object", "x-solidcraft-icon": ICON, "properties": {
                 "name": {"type": "string", "title": "Name", "description": "Replaces the open design with a new, empty one of this name (default Untitled). Undo brings the old design back."}}}},
            {"name": "design", "effect": "edit",  # component.list counts as an edit command (0.47)
             "input_schema": {"type": "object", "x-solidcraft-icon": ICON, "properties": {}}},
        ],
        # One "Code Mode" button with a menu in the Model tab, instead of one generic button per entry.
        "ribbon_groups": [{"label": "Code Mode", "icon": ICON, "entries": ["run", "new", "design"]}],
        "limits": {"fuel": 20000000000, "memory_mib": 128, "deadline_ms": 30000},
    },
}
os.makedirs(os.path.join(HERE, OUT), exist_ok=True)
with open(os.path.join(HERE, OUT, "plugin.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(manifest, f, indent=1, ensure_ascii=False)
print(len(ids), "commands in the app,", len(cmds), "listed; description", len(desc), "chars")
