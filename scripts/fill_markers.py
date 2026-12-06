#!/usr/bin/env python3
"""C2 / C3. Write generated LaTeX into %<<name>> ... %<</name>> blocks.

  python fill_markers.py --tex MAIN.tex --from-dir gtrp/generated [--only a,b] [--dry-run]
  python fill_markers.py --tex MAIN.tex --from-json gtrp/generated/blocks.json
  python fill_markers.py --tex MAIN.tex --list
  python fill_markers.py --tex MAIN.tex --check [--require a,b]
  python fill_markers.py --tex MAIN.tex --compare REGENERATED.tex [--json drift.json]

--from-dir   fills block NAME from NAME.tex in the directory (files without a block are
             reported, never inserted: placing a new block is an edit of the manuscript).
--from-json  fills from {"NAME": "body", ...}.
--list       lists blocks with line ranges and sizes.
--check      exits 1 if a block is empty, opened without closing, nested wrongly, or a
             name in --require is absent.
--compare    drift check: REGENERATED.tex is a scratch copy refilled by the paper's own
             filler. Blocks whose bodies differ were edited by hand (or the generator changed
             since the last fill): list them in meta.marker_drift and read the diff, since a
             hand edit can hide a result (for example a commented-out sentence).

The opener may follow prose on the same line (%<<name>> at the end of a line); the body is
everything between the opener line and the closer line. Writes in place: run it on the
revision branch or copy, never on the only copy of the manuscript.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import texutil as T  # noqa: E402


def block_re(name: str) -> re.Pattern:
    return re.compile(r"(%<<" + re.escape(name) + r">>[ \t]*\n)(.*?)(^[ \t]*%<</" + re.escape(name) + r">>)", re.S | re.M)


def fill(tex: str, name: str, body: str) -> tuple[str, bool]:
    pat = block_re(name)
    if not pat.search(tex):
        return tex, False
    body = body.rstrip("\n") + "\n" if body.strip() else ""
    return pat.sub(lambda m: m.group(1) + body + m.group(3), tex, count=1), True


def structure_errors(lines: list[str]) -> list[str]:
    errs, stack = [], []
    for i, ln in enumerate(lines, 1):
        mo, mc = T.MARK_OPEN.search(ln), T.MARK_CLOSE.match(ln)
        if mo:
            stack.append((mo.group(1), i))
        elif mc:
            if not stack or stack[-1][0] != mc.group(1):
                errs.append(f"L{i}: closer {mc.group(1)} without matching opener")
            else:
                stack.pop()
    errs += [f"L{i}: opener {n} never closed" for n, i in stack]
    return errs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tex", type=Path, required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--from-dir", type=Path)
    g.add_argument("--from-json", type=Path)
    g.add_argument("--list", action="store_true")
    g.add_argument("--check", action="store_true")
    g.add_argument("--compare", type=Path, help="regenerated copy of the manuscript")
    ap.add_argument("--json", type=Path, help="with --compare: write the drift report here")
    ap.add_argument("--only", default="", help="comma-separated block names to fill")
    ap.add_argument("--require", default="", help="with --check: names that must exist")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    tex = a.tex.read_text(encoding="utf-8")
    lines = [T.Line(i, a.tex.name, i, t) for i, t in enumerate(tex.splitlines(), 1)]
    blocks = T.marker_blocks(lines)
    if a.list or a.check:
        names = [b["name"] for b in blocks]
        if a.list:
            for b in blocks:
                print(f"{b['name']:28} L{b['start']}-{b['end']:<6} {len(b['body'])} chars")
        if a.check:
            errs = structure_errors(tex.splitlines())
            errs += [f"block {b['name']} (L{b['start']}) is empty" for b in blocks if not b["body"].strip()]
            errs += [f"required block {n} not found" for n in a.require.split(",") if n and n not in names]
            dups = {n for n in names if names.count(n) > 1}
            errs += [f"block {n} appears more than once" for n in dups]
            print(json.dumps({"blocks": len(blocks), "errors": errs}, indent=1))
            return 1 if errs else 0
        return 0

    if a.compare:
        import difflib
        other = a.compare.read_text(encoding="utf-8")
        ob = {b["name"]: b for b in T.marker_blocks([T.Line(i, "", i, t) for i, t in enumerate(other.splitlines(), 1)])}
        drift = []
        for b in blocks:
            o = ob.get(b["name"])
            if o is None:
                drift.append({"name": b["name"], "line": b["start"], "kind": "absent in regenerated copy"})
            elif o["body"].strip() != b["body"].strip():
                diff = list(difflib.unified_diff(b["body"].splitlines(), o["body"].splitlines(), "manuscript", "regenerated",
                                                 lineterm="", n=0))
                drift.append({"name": b["name"], "line": b["start"], "kind": "differs", "diff": diff[:40]})
        out = {"blocks": len(blocks), "drift": drift}
        if a.json:
            a.json.write_text(json.dumps(out, indent=1), encoding="utf-8")
        print(json.dumps(out, indent=1)[:4000])
        return 1 if drift else 0

    if a.from_dir:
        src = {p.stem: p.read_text(encoding="utf-8") for p in sorted(a.from_dir.glob("*.tex"))}
    else:
        src = json.loads(a.from_json.read_text(encoding="utf-8"))
    only = {x for x in a.only.split(",") if x}
    filled, absent = [], []
    for name, body in src.items():
        if only and name not in only:
            continue
        tex, ok = fill(tex, name, body)
        (filled if ok else absent).append(name)
    if not a.dry_run and filled:
        a.tex.write_text(tex, encoding="utf-8")
    print(json.dumps({"filled": filled, "no_block_in_tex": absent, "dry_run": a.dry_run}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
