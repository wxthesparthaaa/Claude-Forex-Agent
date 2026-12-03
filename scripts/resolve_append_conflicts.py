"""Resolve merge conflicts in the append-only research logs by keeping BOTH sides (the cloud research routine and local sessions both append entries at the end of RESEARCH_INDEX.md / DEVELOPMENT_LOG.md), and regenerate RESEARCH_REGISTRY.csv.
Exits non-zero (and changes nothing else) if any OTHER file is in conflict. Run inside a merge in progress: python scripts/resolve_append_conflicts.py"""
import io
import re
import subprocess
import sys

APPEND_ONLY = ("RESEARCH_INDEX.md", "DEVELOPMENT_LOG.md")
GENERATED = ("RESEARCH_REGISTRY.csv",)


def main():
    conflicted = subprocess.run(["git", "diff", "--name-only", "--diff-filter=U"], capture_output=True, text=True).stdout.split()
    other = [f for f in conflicted if f not in APPEND_ONLY + GENERATED]
    if other:
        print("conflicts in other files, not resolving:", other)
        return 2
    for f in conflicted:
        if f in APPEND_ONLY:
            s = io.open(f, encoding="utf-8", newline="").read()
            nl = "\r\n" if "\r\n" in s else "\n"
            t = s.replace("\r\n", "\n")
            t = re.sub(r"<<<<<<< [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n", lambda m: m.group(1) + ("" if m.group(1).endswith("\n\n") else "\n") + m.group(2), t, flags=re.S)
            assert "<<<<<<<" not in t and ">>>>>>>" not in t
            io.open(f, "w", encoding="utf-8", newline="").write(t.replace("\n", nl))
    if any(f in GENERATED for f in conflicted) or True:
        subprocess.run([sys.executable, "scripts/build_trial_registry.py"], check=True)
    subprocess.run(["git", "add"] + [f for f in conflicted if f in APPEND_ONLY + GENERATED] + list(GENERATED), check=True)
    print("resolved:", conflicted)
    return 0


if __name__ == "__main__":
    sys.exit(main())
