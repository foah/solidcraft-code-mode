"""Query the saved command catalogue: cmdq.py FILE [ids...] | --ids-only PREFIX..."""
import json, sys
sys.stdout.reconfigure(encoding="utf-8")

raw = json.load(open(sys.argv[1], encoding="utf-8"))
text = raw[0]["text"] if isinstance(raw, list) else json.dumps(raw)
text = text[: text.rfind("}") + 1]
data = json.loads(text)
cmds = data["commands"] if isinstance(data, dict) else data
by = {c["id"]: c for c in cmds}
args = sys.argv[2:]
if args and args[0] == "--ids-only":
    for c in cmds:
        if any(c["id"].startswith(p) for p in args[1:]):
            print(c["id"])
    sys.exit()
if args and args[0] == "--dump-ids":
    json.dump(sorted(by), open(args[1], "w"), indent=0)
    print(len(by))
    sys.exit()
for a in args:
    c = by.get(a)
    print(f"== {a}: {(c or {}).get('params', 'MISSING')[:900]}")
