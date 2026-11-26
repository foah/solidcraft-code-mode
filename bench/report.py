"""Sum up a benchmark: report.py [--out bench/results] [--tasks]  (prints Markdown)

Only (task, rep) pairs that every arm has finished are counted, so the arms are compared on the
same work. "Input tokens" is input + cache read + cache write, as in the scx README.
"""
import argparse, json, os, sys
from collections import defaultdict

B = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("--out", default=os.path.join(B, "results"))
ap.add_argument("--tasks", action="store_true", help="add one line per task")
a = ap.parse_args()
sys.stdout.reconfigure(encoding="utf-8")

runs = defaultdict(dict)  # (task, rep) -> arm -> verdict
arms = sorted(d for d in os.listdir(a.out) if os.path.isdir(os.path.join(a.out, d))) if os.path.isdir(a.out) else []
for arm in arms:
    for r in os.listdir(os.path.join(a.out, arm)):
        f = os.path.join(a.out, arm, r, "verdict.json")
        if os.path.exists(f):
            v = json.load(open(f, encoding="utf-8"))
            runs[(v["task"], v["rep"])][arm] = v
pairs = {k: v for k, v in runs.items() if len(v) == len(arms)}
if not pairs:
    raise SystemExit("no finished pair of runs yet")


def tok(v):
    return sum(v.get(k) or 0 for k in ("input_tokens", "cache_read", "cache_write"))


def stats(vs):
    n = len(vs)
    return {"n": n, "pass": sum(v["pass"] for v in vs), "calls": sum(v["calls"] for v in vs) / n,
            "errors": sum(v["call_errors"] for v in vs) / n, "tokens": sum(tok(v) for v in vs) / n,
            "out": sum(v.get("output_tokens") or 0 for v in vs) / n, "cost": sum(v["cost"] or 0 for v in vs) / n,
            "wall": sum(v.get("wall_s") or 0 for v in vs) / n, "total": sum(v["cost"] or 0 for v in vs)}


def table(title, keyf):
    print(f"\n### {title}\n")
    print("| | " + " | ".join(arms) + (" | change |" if len(arms) == 2 else " |"))
    print("|---|" + "---:|" * (len(arms) + (len(arms) == 2)))
    s = {arm: stats([v[arm] for k, v in pairs.items() if keyf(k, v)]) for arm in arms}
    rows = [("Runs passing", lambda x: f"{x['pass']} / {x['n']}", None),
            ("Tool calls per run", lambda x: f"{x['calls']:.1f}", "calls"),
            ("Failed calls per run", lambda x: f"{x['errors']:.1f}", None),
            ("Input tokens per run", lambda x: f"{x['tokens'] / 1000:.0f}k", "tokens"),
            ("Output tokens per run", lambda x: f"{x['out'] / 1000:.1f}k", "out"),
            ("Cost per run", lambda x: f"{x['cost'] * 100:.1f} ¢", "cost"),
            ("Wall time per run", lambda x: f"{x['wall']:.0f} s", "wall"),
            ("Total cost", lambda x: f"${x['total']:.2f}", None)]
    for label, fmt, key in rows:
        line = f"| {label} | " + " | ".join(fmt(s[arm]) for arm in arms)
        if len(arms) == 2:
            p, q = s[arms[0]], s[arms[1]]
            line += " | " + (f"{(q[key] / p[key] - 1) * 100:+.0f} %" if key and p[key] else "") + " |"
        else:
            line += " |"
        print(line)


sets = sorted({v[arms[0]]["set"] for v in pairs.values()})
print(f"Arms: {', '.join(arms)}. {len(pairs)} (task, rep) pairs; model {next(iter(pairs.values()))[arms[0]]['model']}.")
if len(arms) == 2:
    print(f"\"change\" is {arms[1]} against {arms[0]}.")
table("All tasks", lambda k, v: True)
for s in sets:
    table(f"Set: {s}", lambda k, v, s=s: v[arms[0]]["set"] == s)

if a.tasks:
    print("\n### Per task (passes, calls, cost per run)\n")
    print("| task | " + " | ".join(arms) + " |")
    print("|---|" + "---|" * len(arms))
    for t in sorted({k[0] for k in pairs}):
        cells = []
        for arm in arms:
            x = stats([v[arm] for k, v in pairs.items() if k[0] == t])
            cells.append(f"{x['pass']}/{x['n']}, {x['calls']:.1f}, {x['cost'] * 100:.0f} ¢")
        print(f"| {t} | " + " | ".join(cells) + " |")

fails = [(k, arm, v[arm]) for k, v in sorted(pairs.items()) for arm in arms if not v[arm]["pass"]]
if fails:
    print("\n### Failed runs\n")
    for (t, rep), arm, v in fails:
        why = "timed out" if v.get("timed_out") else f"missing {len(v.get('missing', []))}, extra {len(v.get('extra', []))}"
        print(f"- {arm} {t} r{rep}: {why}; {v.get('answer', '')[:120]!r}")
