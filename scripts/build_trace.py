#!/usr/bin/env python3
"""A2. Build the trace (trace/*.yaml) from the extraction plus human corrections.

  python build_trace.py init  --extract gtrp/extract.json --tex MAIN.tex --trace gtrp/trace [--force]
                              [--prefix R=requirements --prefix G=gaps ...]
  python build_trace.py merge --trace gtrp/trace CORRECTIONS.yaml [...]
  python build_trace.py show  --trace gtrp/trace            # counts per file, MISSING per field

init  seeds skeleton files: every ID the paper *defines* (an \\item, description label or
      table row that starts with the ID) becomes a node with its statement and location;
      every other field is MISSING. It never invents links: a link is seeded only when the
      defining text names the target ID (e.g. a gap item that mentions R2, R3).
      Existing files are kept unless --force.
merge deep-merges corrections into the trace. CORRECTIONS.yaml has the form
        {<file stem>: {<id>: {<field>: <value>, ...}, ...}, ...}
      for list files (new IDs are appended) and {<file stem>: {<field>: <value>}} for the
      mapping files meta and evidence. A value of null deletes the field.

Requires PyYAML.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import texutil as T  # noqa: E402

MISSING = "MISSING"
LIST_FILES = ["taxonomy", "requirements", "gaps", "mechanisms", "properties", "assumptions", "claims",
              "hypotheses", "predictions", "metrics", "experiments", "baselines", "subjects"]
MAP_FILES = ["meta", "evidence"]
DEFAULT_PREFIX = {"R": "requirements", "G": "gaps", "H": "hypotheses", "P": "properties"}


class Dumper(yaml.SafeDumper):
    pass


def _str(d, s):
    style = "|" if "\n" in s else None
    return d.represent_scalar("tag:yaml.org,2002:str", s, style=style)


Dumper.add_representer(str, _str)


def dump(obj, path: Path, header: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    txt = yaml.dump(obj, Dumper=Dumper, sort_keys=False, allow_unicode=True, width=110)
    path.write_text(header + txt, encoding="utf-8")


def load(path: Path):
    if not path.exists():
        return None
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def section_for_line(ex: dict, n: int) -> str:
    best = None
    for s in ex["sections"]:
        if s["line"] <= n <= s["end"] and s["level"] <= 3 and (best is None or s["level"] >= best["level"]):
            best = s
    return (best["label"] or best["title"]) if best else f"L{n}"


ITEM_HEAD = re.compile(r"^\s*\\item\s*(?:\[(?P<opt>[^\]]*)\])?\s*")


def _definition(code: str):
    """Return (id, prefix, name, statement) if the line starts an item or table row with an ID."""
    m = ITEM_HEAD.match(code)
    if m:
        rest = code[m.end():]
        head = m.group("opt")
        if head is None and rest.startswith("\\textbf{"):
            e = T.match_brace(rest, len("\\textbf"))
            head, rest = rest[len("\\textbf{"):e], rest[e + 1:]
        if head is None:
            head, rest = rest, ""
        hm = re.match(r"\s*(?:\\textbf\{)?(?P<id>(?P<pfx>[A-Z]{1,3})\d{1,2})\b[:.]?\s*(?P<name>[^}:]*)", head)
        if not hm:
            return None
        name = hm.group("name").strip().rstrip(":")
        if not rest and name:                      # "\item G1: statement" form
            name, rest = "", head[hm.end("id"):].lstrip(":. ")
        stmt = re.sub(r"^\s*(?:\([^)]*\))?\s*[:.]?\s*", "", rest).strip()
        return hm.group("id"), hm.group("pfx"), name, stmt
    rm = re.match(r"^\s*(?P<id>(?P<pfx>[A-Z]{1,3})\d{1,2})\s*&\s*(?P<stmt>[^&]*)", code)
    if rm:
        return rm.group("id"), rm.group("pfx"), "", rm.group("stmt").strip()
    return None


def find_definitions(lines: list[T.Line], ex: dict, prefixes: dict[str, str]) -> dict[str, list[dict]]:
    """Nodes defined in the text: lines that start an item / row with an ID such as R3, G2, P1."""
    found: dict[str, dict] = {}
    doc = next((ln.n for ln in lines if "\\begin{document}" in ln.text), 1)
    for ln in lines[doc - 1:]:
        d = _definition(T.strip_comment(ln.text))
        if not d:
            continue
        ident, pfx, name, stmt = d
        if pfx not in prefixes or ident in found:
            continue
        stmt = stmt.rstrip("\\ ").strip()
        if name:
            stmt = f"{name}: {stmt}" if stmt else name
        found[ident] = {"file": prefixes[pfx], "id": ident, "statement": stmt,
                        "line": ln.n, "loc": f"{section_for_line(ex, ln.n)}, item {ident}"}
    out: dict[str, list[dict]] = {}
    for d in sorted(found.values(), key=lambda x: (x["file"], len(x["id"]), x["id"])):
        out.setdefault(d["file"], []).append(d)
    return out


def ids_in(text: str, pfx: str) -> list[str]:
    return sorted(set(re.findall(r"\b(" + pfx + r"\d{1,2})\b", text)), key=lambda x: (len(x), x))


def init(a) -> int:
    ex = json.loads(Path(a.extract).read_text(encoding="utf-8"))
    lines = T.expand(Path(a.tex))
    prefixes = dict(DEFAULT_PREFIX)
    for p in a.prefix:
        k, v = p.split("=", 1)
        prefixes[k] = v
    defs = find_definitions(lines, ex, prefixes)
    tr = Path(a.trace)
    roles = {}
    for s in ex["sections"]:
        if s["level"] == min(x["level"] for x in ex["sections"]) and s["role"] not in roles:
            roles[s["role"]] = s["label"] or MISSING
    title = next((T.plain(T.brace_arg(T.strip_comment(ln.text), T.strip_comment(ln.text).find("\\title") + 6)[0])
                  for ln in lines if "\\title" in T.strip_comment(ln.text)), MISSING)
    seeds: dict[str, object] = {
        "meta": {"title": title, "approach": MISSING, "tex": str(Path(a.tex)), "bib": ex.get("bib_files", []),
                 "results": [], "approach_changes_substrate": MISSING,
                 "sections": {"abstract": "abstract" if ex.get("abstract") else MISSING,
                              "intro": roles.get("intro", MISSING), "gaps": MISSING,
                              "approach": roles.get("approach", MISSING), "design": roles.get("design", MISSING),
                              "results": roles.get("results", MISSING), "discussion": roles.get("discussion", MISSING),
                              "threats": roles.get("threats", MISSING), "conclusion": roles.get("conclusion", MISSING)}},
        "evidence": {"search": {"strings_reported": MISSING, "sources": [], "rerunnable": MISSING, "manuscript_loc": MISSING},
                     "limitations": [],
                     "taxonomy": {"raters": MISSING, "llm_assisted": MISSING, "agreement": MISSING,
                                  "holdout_test": MISSING, "codebook": MISSING, "manuscript_loc": MISSING},
                     "self_rating": {"table_label": MISSING, "present": MISSING, "basis": MISSING,
                                     "states_basis": MISSING, "manuscript_loc": MISSING}},
    }
    for d in defs.get("requirements", []):
        seeds.setdefault("requirements", []).append({
            "id": d["id"], "statement": d["statement"], "derived_from": MISSING,
            "solution_independent": MISSING, "fixed_before_design": MISSING, "manuscript_loc": d["loc"]})
    for d in defs.get("gaps", []):
        seeds.setdefault("gaps", []).append({
            "id": d["id"], "statement": d["statement"], "falsifiable_form": MISSING, "kind": MISSING,
            "requirements": ids_in(d["statement"], "R") or MISSING, "families_rated": MISSING,
            "rating_rubric": MISSING, "rating_evidence": MISSING, "second_rater": MISSING,
            "counterexample_search": MISSING, "status": MISSING, "disclosed_at": [],
            "evidence_conditions": {"thr": MISSING, "ext": MISSING, "pos": MISSING, "abl": MISSING, "asm": MISSING},
            "flags": {"untested": False, "refuted": False, "subset": False},
            "verdict": MISSING, "missing": "", "confidence": MISSING, "would_change_it": MISSING,
            "manuscript_loc": d["loc"]})
        seeds.setdefault("claims", []).append({
            "id": "C" + d["id"][1:], "gap": d["id"], "text": d["statement"], "match": [re.escape(d["id"])],
            "mechanisms": MISSING, "properties": MISSING, "epistemic_status": MISSING, "assumptions": MISSING,
            "hypotheses": MISSING, "manuscript_locs": [d["loc"]], "inferred": True})
    for d in defs.get("hypotheses", []):
        rq = re.search(r"\bRQ(\d+)", " ".join(T.strip_comment(x.text) for x in lines[d["line"] - 2:d["line"] + 1]))
        seeds.setdefault("hypotheses", []).append({
            "id": d["id"], "rq": f"RQ{rq.group(1)}" if rq else MISSING, "text": d["statement"],
            "gaps": ids_in(d["statement"], "G") or MISSING, "preregistered": MISSING, "threshold": MISSING,
            "threshold_added_in_revision": False, "refutation_condition": MISSING, "primary_metric": MISSING,
            "metric_validated_on_null_runs": MISSING, "positive_control": MISSING, "ablation": MISSING,
            "subjects": MISSING, "result_marker": MISSING, "outcome": MISSING, "manuscript_loc": d["loc"]})
    # RQ items often carry the hypothesis inline: "RQ1 ... H1: ..."
    for ln in lines:
        code = T.strip_comment(ln.text)
        for m in re.finditer(r"\bH(\d{1,2}):\s*(.+?)(?=\\item|$)", code):
            hid = f"H{m.group(1)}"
            if not any(h["id"] == hid for h in seeds.get("hypotheses", [])):
                rq = re.search(r"RQ(\d+)", code)
                seeds.setdefault("hypotheses", []).append({
                    "id": hid, "rq": f"RQ{rq.group(1)}" if rq else MISSING, "text": m.group(2).strip(),
                    "gaps": ids_in(code, "G") or MISSING, "preregistered": MISSING, "threshold": MISSING,
                    "threshold_added_in_revision": False, "refutation_condition": MISSING, "primary_metric": MISSING,
                    "metric_validated_on_null_runs": MISSING, "positive_control": MISSING, "ablation": MISSING,
                    "subjects": MISSING, "result_marker": MISSING, "outcome": MISSING,
                    "manuscript_loc": f"{section_for_line(ex, ln.n)}, {('RQ' + rq.group(1)) if rq else hid}"})
    for d in defs.get("properties", []):
        seeds.setdefault("properties", []).append({
            "id": d["id"], "statement": d["statement"], "requirement": (ids_in(T.strip_comment(lines[d['line'] - 1].text), "R") or [MISSING])[-1],
            "mechanisms": MISSING, "checked_by": MISSING, "manuscript_loc": d["loc"]})
    for f in LIST_FILES:
        seeds.setdefault(f, [])
    header = ("# Seeded by build_trace.py init from {}. Fill MISSING fields by reading the paper;\n"
              "# never fill a link the paper does not make. See templates/trace_schema.yaml.\n").format(a.extract)
    written, kept = [], []
    for name, obj in seeds.items():
        p = tr / f"{name}.yaml"
        if p.exists() and not a.force:
            kept.append(p.name)
            continue
        dump(obj, p, header)
        written.append(p.name)
    print(json.dumps({"written": written, "kept": kept,
                      "defined": {k: [d["id"] for d in v] for k, v in defs.items()}}, indent=1))
    return 0


def deep_merge(dst, src):
    for k, v in src.items():
        if v is None:
            dst.pop(k, None)
        elif isinstance(v, dict) and isinstance(dst.get(k), dict):
            deep_merge(dst[k], v)
        else:
            dst[k] = v
    return dst


def merge(a) -> int:
    tr = Path(a.trace)
    report = {}
    for cpath in a.corrections:
        corr = yaml.safe_load(Path(cpath).read_text(encoding="utf-8")) or {}
        for stem, body in corr.items():
            p = tr / f"{stem}.yaml"
            cur = load(p)
            if stem in MAP_FILES or isinstance(cur, dict):
                cur = deep_merge(cur or {}, body)
                n = len(body)
            else:
                cur = cur or []
                by_id = {x["id"]: x for x in cur}
                n = 0
                for ident, fields in body.items():
                    if fields is None:
                        cur = [x for x in cur if x["id"] != ident]
                        by_id.pop(ident, None)
                    elif ident in by_id:
                        deep_merge(by_id[ident], fields)
                    else:
                        node = {"id": ident, **fields}
                        cur.append(node)
                        by_id[ident] = node
                    n += 1
            dump(cur, p)
            report[stem] = report.get(stem, 0) + n
    print(json.dumps({"merged": report}))
    return 0


def count_missing(x) -> int:
    if x == MISSING:
        return 1
    if isinstance(x, dict):
        return sum(count_missing(v) for v in x.values())
    if isinstance(x, list):
        return sum(count_missing(v) for v in x)
    return 0


def show(a) -> int:
    tr = Path(a.trace)
    rows = []
    for name in MAP_FILES + LIST_FILES:
        obj = load(tr / f"{name}.yaml")
        n = len(obj) if isinstance(obj, list) else (1 if obj else 0)
        rows.append((name, n, count_missing(obj)))
    print(f"{'file':14} {'nodes':>5} {'MISSING':>8}")
    for r in rows:
        print(f"{r[0]:14} {r[1]:5} {r[2]:8}")
    print(f"{'total':14} {sum(r[1] for r in rows):5} {sum(r[2] for r in rows):8}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init")
    p.add_argument("--extract", required=True)
    p.add_argument("--tex", required=True)
    p.add_argument("--trace", required=True)
    p.add_argument("--prefix", action="append", default=[], help="ID prefix → file, e.g. R=requirements")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("merge")
    p.add_argument("--trace", required=True)
    p.add_argument("corrections", nargs="+")
    p = sub.add_parser("show")
    p.add_argument("--trace", required=True)
    a = ap.parse_args()
    return {"init": init, "merge": merge, "show": show}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
