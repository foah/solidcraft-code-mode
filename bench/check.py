"""Check a final design against a task's expected bodies, as the scx benchmark does.

A run passes when every expected body is matched by a different body of the design with its
volume within 0.1 % and every bounding-box coordinate within 0.05 mm, and no other body is left.
Names are not compared: the model may name bodies as it likes.

    check.py TASKS.json TASK FINAL.json     prints the verdict as JSON
"""
import json, sys

VOL_REL, BBOX_ABS = 1e-3, 0.05


def actual_bodies(final):
    out = []
    for b in (final.get("measure") or {}).get("bodies", []):
        bb = b.get("bbox") or {}
        out.append({"name": b.get("name"), "volume": b.get("volume_mm3"),
                    "bbox": [bb.get("min"), bb.get("max")] if bb else None})
    return out


def fits(exp, act):
    v = act["volume"]
    if v is None or act["bbox"] is None or None in act["bbox"]:
        return False
    if abs(v - exp["volume"]) > VOL_REL * abs(exp["volume"]):
        return False
    return all(abs(act["bbox"][i][k] - exp["bbox"][i][k]) <= BBOX_ABS for i in range(2) for k in range(3))


def match(expected, actual):
    """Maximum bipartite matching (Kuhn), so identical bodies cannot steal each other's partner."""
    cand = [[j for j, b in enumerate(actual) if fits(e, b)] for e in expected]
    owner = {}

    def take(i, seen):
        for j in cand[i]:
            if j in seen:
                continue
            seen.add(j)
            if j not in owner or take(owner[j], seen):
                owner[j] = i
                return True
        return False

    for i in range(len(expected)):
        take(i, set())
    return {i: j for j, i in owner.items()}


def check(task, final):
    expected, actual = task["bodies"], actual_bodies(final)
    m = match(expected, actual)
    missing = [e["name"] for i, e in enumerate(expected) if i not in m]
    used = set(m.values())
    extra = [b["name"] for j, b in enumerate(actual) if j not in used]
    near = []
    for i, e in enumerate(expected):  # for a failed body, the closest actual body helps the report
        if i in m or not actual:
            continue
        best = min((b for b in actual if b["volume"] is not None), default=None,
                   key=lambda b: abs(b["volume"] - e["volume"]))
        if best:
            near.append({"expected": e["name"], "want_vol": e["volume"], "closest": best["name"],
                         "vol": round(best["volume"], 4), "bbox": best["bbox"]})
    return {"pass": not missing and not extra, "expected": len(expected), "matched": len(m),
            "missing": missing, "extra": extra, "near": near[:5]}


if __name__ == "__main__":
    tasks = json.load(open(sys.argv[1], encoding="utf-8"))
    final = json.load(open(sys.argv[3], encoding="utf-8"))
    print(json.dumps(check(tasks[sys.argv[2]], final), indent=1))
