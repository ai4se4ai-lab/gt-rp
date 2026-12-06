#!/usr/bin/env python3
"""C7. Apply drop-in replacements to the manuscript copy and write the change log.

  python apply_changes.py --tex MAIN.tex --changes gtrp/revision/changes.yaml --log gtrp/revision/changes.md
                          [--dry-run] [--orig ORIG.tex] [--log-only]

changes.yaml is a list of entries:
  - id: CH-07
    resolves: [AUD-03, AUD-11]
    section: "sec:results, RQ5 answer"
    old: |
      <exact LaTeX that occurs exactly once>
    new: |
      <replacement>
    why: "<one or two sentences>"
  - id: CH-08
    generated: "analysis/paper_text_gtrp.py: abstract_results"   # a change made in a generator, not the .tex
    resolves: [...]
    section: abstract
    block: abstract_results           # optional: OLD/NEW are read from this marker block in --orig / --tex
    why: "..."

Every `old` must occur exactly once in the document *as it stands when the entry is applied*
(entries apply in order); otherwise nothing is written. Entries with `generated:` are only
logged (the generator and the filler make the change); with `block:` and `--orig` their OLD and NEW
are the block's contents before and after the filler ran. `--log-only` rewrites the log without
touching the .tex (run it again after the filler). The log is the C7 format:
location, OLD, NEW, WHY, with the AUD IDs.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from texutil import expand, marker_blocks  # noqa: E402


def block_text(path: Path | None, name: str) -> str:
    if not path or not path.exists():
        return ""
    for b in marker_blocks(expand(path)):
        if b["name"] == name:
            return b["body"]
    return f"(no block {name})"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tex", type=Path, required=True)
    ap.add_argument("--changes", type=Path, required=True)
    ap.add_argument("--log", type=Path, required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--orig", type=Path, help="pre-revision manuscript, for OLD of generated blocks")
    ap.add_argument("--log-only", action="store_true", help="write the log only; do not apply")
    a = ap.parse_args()

    tex = a.tex.read_text(encoding="utf-8")
    entries = yaml.safe_load(a.changes.read_text(encoding="utf-8")) or []
    errors, applied, log = [], [], ["# Change log", "",
                                     f"Manuscript: `{a.tex}`. Entries apply in order; generated entries are made by the "
                                     "named generator and filler.", ""]
    for e in entries:
        old, new = (e.get("old") or "").rstrip("\n"), (e.get("new") or "").rstrip("\n")
        if e.get("generated") and e.get("block"):
            old, new = block_text(a.orig, e["block"]), block_text(a.tex, e["block"])
        elif not e.get("generated") and not a.log_only:
            n = tex.count(old) if old else 0
            if n != 1:
                errors.append(f"{e.get('id')}: OLD occurs {n} times (must be exactly once): {old[:90]!r}")
                continue
            tex = tex.replace(old, new, 1)
            applied.append(e.get("id"))
        res = ", ".join(e.get("resolves") or []) or "—"
        log += [f"### {e.get('id')} (resolves {res})  Section: {e.get('section', '?')}"
                + (f"  [generated: {e['generated']}]" if e.get("generated") else ""), "", "OLD:", "```latex", old, "```",
                "NEW:", "```latex", new, "```", f"WHY: {e.get('why', '')}", ""]
    if errors:
        print("\n".join(errors), file=sys.stderr)
        print(f"not written: {len(errors)} entries failed", file=sys.stderr)
        return 1
    if not a.dry_run:
        if not a.log_only:
            a.tex.write_text(tex, encoding="utf-8")
        a.log.parent.mkdir(parents=True, exist_ok=True)
        a.log.write_text("\n".join(log) + "\n", encoding="utf-8")
    print(f"applied {len(applied)} tex changes, logged {len(entries)} entries" + (" (dry run)" if a.dry_run else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
