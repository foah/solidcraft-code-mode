"""Write codemode/tests/*.json: one plugin test case per vocabulary feature, volumes worked out by hand."""
import json, math, os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pi = math.pi
CASES = {
    "plate": ("box(60, 40, 8, {name: 'Plate'});\nfor (const [x, y] of [[8, 8], [52, 8], [8, 32], [52, 32]]) hole([x, y, 8], 6);",
              1, 60 * 40 * 8 - 4 * pi * 9 * 8),
    "hollow": ("box(40, 30, 20, {name: 'Case'}); hollow(2, {open: 'top'})", 1, 40 * 30 * 20 - 36 * 26 * 18),
    "sketch_hole": ("const s = sketch('XY'); s.rect([0, 0], [40, 20]).circle([20, 10], {d: 10}); s.extrude(5, {name: 'P'})",
                    1, (800 - pi * 25) * 5),
    "revolve": ("sketch('XZ').rect([5, 0], [10, 20]).revolve('Z', {name: 'Ring'})", 1, pi * (100 - 25) * 20),
    "cut_last": ("box(20, 20, 20, {name: 'B'}); cylinder(20, {d: 10, at: [10, 10, 0], op: 'cut'})", 1, 8000 - pi * 25 * 20),
    "fillet": ("box(20, 20, 20, {name: 'F'}); fillet([[10, 0, 20]], 2)", 1, 8000 - (4 - pi) * 20),
    "move_copy": ("box(10, 10, 10, {name: 'A'}); move('A', {by: [20, 0, 0], copy: true})", 2, 2000),
    "parts": ("part('Base', () => box(50, 50, 5, {name: 'Base'}));\nfor (let i = 0; i < 3; i++) part('Post' + i, () => cylinder(10, {d: 4, at: [10 + 15 * i, 25, 5], name: 'Post' + i}))",
              4, 50 * 50 * 5 + 3 * pi * 4 * 10),
    "slot_xz": ("box(40, 10, 20, {name: 'W'}); sketch('XZ').slot([20, 10], 20, 6).extrude(10, {op: 'cut'})", 1,
                8000 - (14 * 6 + pi * 9) * 10),
    "loft": ("const a = sketch('XY').rect_center([0, 0], 20, 20); const b = sketch('XY', {offset: 10}).rect_center([0, 0], 10, 10); loft([a, b], {name: 'L'})",
             1, 10 / 3 * (400 + 100 + math.sqrt(400 * 100))),
    "combine": ("box(20, 20, 20, {name: 'T'}); sphere({d: 10, at: [10, 10, 20], name: 'S'}); combine('T', ['S'], {op: 'cut'})",
                1, 8000 - 4 / 3 * pi * 125 / 2),
}
# The examples of the tool description, run exactly as the agent reads them.
text = open(os.path.join(HERE, "tools", "run_description.txt"), encoding="utf-8").read()
examples = ["//" + e for e in text.split("\nExamples:\n")[1].split("//")[1:]]
assert len(examples) == 3
slot = 14 * 6 + pi * 9
for name, code, vol in zip(("ex_plate", "ex_case", "ex_ring"), examples, (
        60 * 40 * 8 - 4 * pi * 9 * 8,
        (2400 - (4 - pi) * 16) * 20 - (56 * 36 - (4 - pi) * 4) * 18 - slot * 2,
        pi * (400 - 100) * 8)):
    CASES[name] = (code, 1, vol)
out = os.path.join(HERE, "codemode", "tests")
os.makedirs(out, exist_ok=True)
for f in os.listdir(out):
    os.remove(os.path.join(out, f))
for name, (code, n, vol) in CASES.items():
    case = {"entry": "run", "params": {"code": code},
            "expect": {"model": {"body_count": n, "total": {"volume_mm3": round(vol, 3)}}}}
    json.dump(case, open(os.path.join(out, name + ".json"), "w", newline="\n"), indent=1)
errors = {
    "err_js": ("box(10, 10, 10);\nundefinedThing(3);", "line 2: ReferenceError"),
    "err_body": ("box(10, 10, 10, {name: 'Block'});\nfillet(edges(Block), 1)", "quote it: 'Block'"),
    "err_line": ("var a = 1;\nvar c = null;\nc.x;", "line 3: TypeError"),
    "err_syntax": ("var a = 1;\nvar c = ;", "at line 2"),
    "err_opt": ("box(10, 10, 10, {nme: 'x'})", "unknown option"),
    "err_cmd": ("box(10, 10, 10); hole([50, 50, 50], 3)", "solid.hole"),
    "err_help": ("help('box')", "help takes a command id"),
    "err_help_id": ("help('no.such')", "not a command a script can run"),
    "err_help_near": ("help('sketch.arc')", "close ones: sketch.arc"),
}
for name, (code, msg) in errors.items():
    json.dump({"entry": "run", "params": {"code": code}, "expect": {"error": "invalid_input" if name != "err_cmd" else "command_failed", "message": msg}},
              open(os.path.join(out, name + ".json"), "w", newline="\n"), indent=1)
json.dump({"entry": "run", "params": {"code": "1 + 1"}, "expect": {"reply": {"result": ["2", "no geometry changed; bodies: 0, total volume 0"]}}},
          open(os.path.join(out, "print_last.json"), "w", newline="\n"), indent=1)
# file.new (the `file` group, granted by default in plugin test) empties the design inside the call.
json.dump({"entry": "new", "params": {"name": "Bracket"},
           "expect": {"reply": {"result": ["new empty design 'Bracket'; every run from now on builds in it"]}, "model": {"body_count": 0}}},
          open(os.path.join(out, "new_entry.json"), "w", newline="\n"), indent=1)
json.dump({"entry": "run", "params": {"code": "box(10, 10, 10, {name: 'A'}); cmd('file.new', {}); box(5, 5, 5, {name: 'B'})"},
           "expect": {"model": {"body_count": 1, "total": {"volume_mm3": 125}}}},
          open(os.path.join(out, "new_in_run.json"), "w", newline="\n"), indent=1)
# help() prints without touching the design; the reads return the fields the description lists.
json.dump({"entry": "run", "params": {"code": "help('solid.remove')"}, "expect": {"model": {"body_count": 0}}},
          open(os.path.join(out, "help.json"), "w", newline="\n"), indent=1)
json.dump({"entry": "run", "params": {"code": "help()"}, "expect": {"model": {"body_count": 0}}},
          open(os.path.join(out, "help_list.json"), "w", newline="\n"), indent=1)
shape = ("box(10, 10, 10, {name: 'A'}); const k = o => Object.keys(o).join();\n"
         "const f = faces('A')[0]; [k(measure('A')), bodies().join(), k(edges('A')[0]), k(f), f.normal.length].join(';')")
json.dump({"entry": "run", "params": {"code": shape}, "expect": {"reply": {"result": [
    "volume,bbox,faces;A;name,mid,length;name,point,area,normal;3", "+ A: vol 1000  bbox [0,0,0]..[10,10,10]  faces 6",
    "bodies now: 1, total volume 1000"]}}}, open(os.path.join(out, "reads.json"), "w", newline="\n"), indent=1)
# Colour: by name (option and function), then by hex (3 and 6 digits, upper case); the last colour of a body wins.
# The reply lists the colours; volumes are unchanged by painting.
box_vol = "+ {0}: vol 1000  bbox [{1}]..[{2}]  faces 6"
json.dump({"entry": "run", "params": {"code": "box(10, 10, 10, {name: 'A', color: 'red'}); box(10, 10, 10, {name: 'B', at: [20, 0, 0]}); color(['B'], 'Yellow')"},
           "expect": {"model": {"body_count": 2, "total": {"volume_mm3": 2000}}, "reply": {"result": [
               "colour #e02020: A", "colour #ffcc00: B",
               box_vol.format("A", "0,0,0", "10,10,10"), box_vol.format("B", "20,0,0", "30,10,10"), "bodies now: 2, total volume 2000"]}}},
          open(os.path.join(out, "color_name.json"), "w", newline="\n"), indent=1)
json.dump({"entry": "run", "params": {"code": "box(10, 10, 10, {name: 'A'}); cylinder(10, {d: 4, name: 'C', at: [20, 0, 0], color: '#1C1C1E'}); color('A', '#b9964a'); color('A', '#F00')"},
           "expect": {"model": {"body_count": 2, "total": {"volume_mm3": round(1000 + pi * 4 * 10, 3)}}, "reply": {"result": [
               "colour #1c1c1e: C", "colour #ff0000: A",
               box_vol.format("A", "0,0,0", "10,10,10"), "+ C: vol 125.6637  bbox [18,-2,0]..[22,2,10]  faces 3", "bodies now: 2, total volume 1125.664"]}}},
          open(os.path.join(out, "color_hex.json"), "w", newline="\n"), indent=1)
print(len(os.listdir(out)), "cases")
