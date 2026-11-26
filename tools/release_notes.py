"""Print the release notes of one version from CHANGELOG.md.

usage: python -I tools/release_notes.py VERSION [--changelog FILE]

The notes are the lines between the heading `## [VERSION]` and the next `## ` heading (the heading itself is
not printed). Exits 1 if CHANGELOG.md exists but has no such section, or if the section is empty. If there is
no CHANGELOG.md at all, it prints a one-line note and exits 0.
"""
import os, re, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
version = sys.argv[1]
path = sys.argv[sys.argv.index("--changelog") + 1] if "--changelog" in sys.argv else os.path.join(HERE, "CHANGELOG.md")
if not os.path.exists(path):
    print(f"Code Mode {version}")
    sys.exit(0)
lines = open(path, encoding="utf-8").read().splitlines()
head = re.compile(r"^## \[" + re.escape(version) + r"\]")
start = next((i for i, l in enumerate(lines) if head.match(l)), None)
if start is None:
    sys.exit(f"{path} has no section '## [{version}]'")
end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
notes = "\n".join(lines[start + 1:end]).strip()
if not notes:
    sys.exit(f"the section '## [{version}]' of {path} is empty")
print(notes)
