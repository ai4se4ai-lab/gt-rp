#!/usr/bin/env python3
"""C3. Render the gap-closure figure and tables from trace/*.yaml into marker-block bodies.

  python render_figures.py --trace gtrp/trace --tex MAIN.tex --out gtrp/generated
                           [--templates DIR] [--spacing 0.78] [--sweeps 6]

Writes into --out (one file per marker block, ready for fill_markers.py --from-dir):
  fig_traceability.tex   TikZ traceability diagram (barycentre layout to reduce crossings)
  tab_gap_closure.tex    verdict table with evidence conditions
  tab_predictions.tex    taxonomy prediction scorecard (if predictions.yaml has entries)
  gap_closure_text.tex   one paragraph per gap: closure_text from gaps.yaml, else a DRAFT
  gtrp_thresholds.tex    hypotheses' thresholds and refutation conditions (added-in-revision tagged)
  gtrp_preamble.tex      only what the preamble lacks: TikZ libraries, L column type,
                         coverage boxes, semantic colours mapped to the paper's palette
Also prints the edges and crossings count so layouts can be compared.

All text comes from the trace (LaTeX source). Numbers must come from marker macros or the
results the trace points to; the script never invents values. Needs jinja2 and PyYAML.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import jinja2
import yaml

MISSING = "MISSING"
HERE = Path(__file__).resolve().parent
VERDICT_STYLE = {"closed": ("vClosed", "Closed"), "closed_under_assumptions": ("vAssume", "Closed under asm."),
                 "partially_closed": ("vPartial", "Partially closed"), "not_closed": ("vNot", "Not closed"),
                 "untested": ("vUntested", "Untested"), "not_targeted": ("vNotTarget", "Not targeted"),
                 MISSING: ("vMissing", "No verdict")}
ORDER = ["untested", "not_closed", "partially_closed", "closed_under_assumptions", "closed"]
OKABE_ITO = {"closed": "009E73", "partial": "E69F00", "not_closed": "D55E00"}
OKABE_CLASSES = ["0072B2", "E69F00", "999999", "56B4E9", "009E73", "CC79A7", "F0E442"]
SYM = {"yes": r"\cfull", "partial": r"\chalf", "no": r"\cnone"}


def miss(x) -> bool:
    return x is None or x == MISSING or x == "" or x == []


def as_list(x):
    return [] if miss(x) else (x if isinstance(x, list) else [x])


def natkey(s: str):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", str(s))]


def load(tr: Path, name: str):
    p = tr / f"{name}.yaml"
    return (yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else None) or ([] if name not in ("meta",) else {})


def key(prefix: str, ident: str) -> str:
    return prefix + re.sub(r"[^A-Za-z0-9]", "x", str(ident))


def crossings(cols: list[list[str]], edges: set[tuple[str, str]]) -> int:
    n = 0
    for a, b in zip(cols, cols[1:]):
        pa, pb = {x: i for i, x in enumerate(a)}, {x: i for i, x in enumerate(b)}
        es = [(pa[s], pb[d]) for s, d in edges if s in pa and d in pb]
        for i in range(len(es)):
            for j in range(i + 1, len(es)):
                if (es[i][0] - es[j][0]) * (es[i][1] - es[j][1]) < 0:
                    n += 1
    return n


def barycentre(cols: list[list[str]], edges: set[tuple[str, str]], sweeps: int, fixed: int | None) -> list[list[str]]:
    nb: dict[str, set[str]] = {}
    for s, d in edges:
        nb.setdefault(s, set()).add(d)
        nb.setdefault(d, set()).add(s)
    best, best_c = [list(c) for c in cols], crossings(cols, edges)
    cur = [list(c) for c in cols]
    for sw in range(sweeps):
        rng = range(1, len(cur)) if sw % 2 == 0 else range(len(cur) - 2, -1, -1)
        for ci in rng:
            if ci == fixed:
                continue
            ref = cur[ci - 1] if sw % 2 == 0 else cur[ci + 1]
            pos = {x: i / max(1, len(ref) - 1) for i, x in enumerate(ref)}
            own = {x: i / max(1, len(cur[ci]) - 1) for i, x in enumerate(cur[ci])}
            def bc(x):
                ps = [pos[y] for y in nb.get(x, ()) if y in pos]
                return sum(ps) / len(ps) if ps else own[x]
            cur[ci] = sorted(cur[ci], key=lambda x: (bc(x), own[x]))
        c = crossings(cur, edges)
        if c < best_c:
            best, best_c = [list(x) for x in cur], c
    return best


def tex_has(tex: str, pat: str) -> bool:
    return re.search(pat, tex) is not None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trace", type=Path, required=True)
    ap.add_argument("--tex", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--templates", type=Path, default=HERE.parent / "templates")
    ap.add_argument("--spacing", type=float, default=0.78)
    ap.add_argument("--sweeps", type=int, default=8)
    a = ap.parse_args()

    tr = a.trace
    meta = load(tr, "meta")
    tax = [x for x in load(tr, "taxonomy") if x.get("in_figure", True)]
    reqs, gaps, mechs = load(tr, "requirements"), load(tr, "gaps"), load(tr, "mechanisms")
    hyps, claims, preds = load(tr, "hypotheses"), load(tr, "claims"), load(tr, "predictions")
    tex = a.tex.read_text(encoding="utf-8")
    palette = meta.get("palette") or {}

    # ---- nodes and edges
    K = {"leaf": "l", "req": "r", "gap": "g", "mech": "m", "hyp": "h"}
    edges: set[tuple[str, str]] = set()
    for lf in tax:
        for r in as_list(lf.get("requirements")):
            edges.add((key("l", lf["id"]), key("r", r)))
    for g in gaps:
        for r in as_list(g.get("requirements")):
            edges.add((key("r", r), key("g", g["id"])))
    gm = {(m_g, m["id"]) for m in mechs for m_g in as_list(m.get("gaps"))}
    gm |= {(c.get("gap"), mid) for c in claims if c.get("gap") for mid in as_list(c.get("mechanisms"))}
    edges |= {(key("g", gid), key("m", mid)) for gid, mid in gm if gid and mid}
    abl_of = {m.get("ablation"): m["id"] for m in mechs if not miss(m.get("ablation"))}
    for h in hyps:
        ms = set(as_list(h.get("mechanisms"))) | {abl_of[x] for x in as_list(h.get("ablation")) if x in abl_of}
        for mid in ms:
            edges.add((key("m", mid), key("h", h["id"])))
    ids = {"l": [key("l", x["id"]) for x in tax], "r": [key("r", x["id"]) for x in reqs],
           "g": [key("g", x["id"]) for x in gaps], "m": [key("m", x["id"]) for x in mechs],
           "h": [key("h", x["id"]) for x in hyps]}
    known = set(sum(ids.values(), []))
    dangling = sorted({e for e in edges if e[0] not in known or e[1] not in known})
    edges = {e for e in edges if e not in dangling}
    cols = [sorted(ids[c], key=natkey) for c in "lrgmh"]
    before = crossings(cols, edges)
    cols = barycentre(cols, edges, a.sweeps, fixed=2)
    after = crossings(cols, edges)
    nmax = max((len(c) for c in cols), default=1)
    ys: dict[str, float] = {}
    for c in cols:
        n = len(c)
        for i, x in enumerate(c):
            ys[x] = round(-((i * (nmax - 1) / (n - 1)) if n > 1 else (nmax - 1) / 2) * a.spacing, 3)
    deg_in = {x: 0 for x in known}
    deg_out = {x: 0 for x in known}
    for s, d in edges:
        deg_out[s] += 1
        deg_in[d] += 1

    cls = lambda x: str(x.get("colour_class", x.get("control_class")))   # noqa: E731
    classes = sorted({cls(x) for x in tax})
    leafcol = {c: palette.get("leaf_classes", {}).get(c, f"gtrpClass{i}") for i, c in enumerate(classes)}

    def mk(col, items, label, missing_fn):
        out = []
        for x in items:
            k = key(col, x["id"])
            out.append({"key": k, "id": x["id"], "label": label(x), "y": ys.get(k, 0), "missing": missing_fn(x, k),
                        "colour": leafcol.get(cls(x), "black")})
        return out
    gap_by = {g["id"]: g for g in gaps}
    leaves = mk("l", tax, lambda x: x.get("label", x["id"]), lambda x, k: deg_out[k] == 0 or x.get("inferred") is True)
    rq = mk("r", reqs, lambda x: x.get("label") or str(x.get("statement", "")).split(":")[0][:40],
            lambda x, k: deg_out[k] == 0)
    gp = []
    for x in mk("g", gaps, lambda x: x["id"], lambda x, k: gap_by[x["id"]].get("status") != "not_targeted" and deg_out[k] == 0):
        g = gap_by[x["id"]]
        v = g.get("verdict", MISSING) or MISSING
        parts = g.get("verdict_parts") or []
        if parts:
            v_weak = min((p["verdict"] for p in parts), key=lambda z: ORDER.index(z) if z in ORDER else 99)
            style = VERDICT_STYLE.get(v_weak, VERDICT_STYLE[MISSING])[0]
            # the figure's verdict box is narrow: weakest part + "(split)"; the table lists the parts
            lab = VERDICT_STYLE.get(v_weak, VERDICT_STYLE[MISSING])[1] + " (split)"
        else:
            style, lab = VERDICT_STYLE.get(v, VERDICT_STYLE[MISSING])
        x.update(verdict_style=style, verdict_label=lab)
        gp.append(x)
    me = mk("m", mechs, lambda x: x.get("label", x["id"]), lambda x, k: (deg_in[k] == 0 and not x.get("substrate")) or deg_out[k] == 0)
    hy = mk("h", hyps, lambda x: f"{x.get('rq', '')} / {x['id']}" if not miss(x.get("rq")) else x["id"],
            lambda x, k: deg_in[k] == 0)
    missing_keys = {n["key"] for n in leaves + rq + gp + me + hy if n["missing"]}
    edge_list = [{"src": s, "dst": d, "missing": s in missing_keys or d in missing_keys} for s, d in sorted(edges)]

    widths = {"leaf": 27, "req": 30, "mech": 30}
    xs = {"leaf": 1.5, "req": 5.0, "gap": 7.9, "mech": 10.6, "hyp": 13.5, "verdict": 15.9}
    xs["verdict_ctrl"] = round((xs["verdict"] - xs["gap"]) / 2, 2)
    env = jinja2.Environment(loader=jinja2.FileSystemLoader(str(a.templates)), keep_trailing_newline=True,
                             undefined=jinja2.StrictUndefined, autoescape=False)
    a.out.mkdir(parents=True, exist_ok=True)
    noun = meta.get("leaf_noun", "taxonomy leaves")
    fig = env.get_template("fig_traceability.tex.j2").render(
        leaves=leaves, requirements=rq, gaps=gp, mechanisms=me, hypotheses=hy, edges=edge_list,
        x=xs, top=0.45, w=widths, leaf_noun=noun)
    (a.out / "fig_traceability.tex").write_text(fig, encoding="utf-8")

    bottom = r"\botrule" if "\\botrule" in tex else r"\bottomrule"
    from check_trace import Trace, compute_verdict  # noqa: E402  (same directory)
    t = Trace(tr)
    rows = []
    claim_for = {c.get("gap"): c for c in claims if c.get("gap")}
    for g in gaps:
        comp, cond, missing = compute_verdict(t, g)
        v = g.get("verdict", MISSING) or MISSING
        parts = g.get("verdict_parts") or []
        lab = (" / ".join(VERDICT_STYLE.get(p["verdict"], VERDICT_STYLE[MISSING])[1] for p in parts)
               if parts else VERDICT_STYLE.get(v, VERDICT_STYLE[MISSING])[1])
        na = g.get("status") == "not_targeted"
        rows.append({"id": g["id"], "claim": g.get("short") or (claim_for.get(g["id"], {}).get("text") or g.get("statement", ""))[:160],
                     **{k: ("--" if na else SYM.get(cond.get(k, "no"), r"\cnone")) for k in ("thr", "ext", "pos", "abl", "asm")},
                     "verdict_label": lab,
                     "evidence": g.get("evidence_text") or (g.get("missing") or "; ".join(missing) or "--")})
    tab = env.get_template("fig_gap_closure.tex.j2").render(gaps=rows, bottomrule=bottom, w={"claim": 0.21, "verdict": 0.11, "evidence": 0.25})  # fractions of \textwidth
    (a.out / "tab_gap_closure.tex").write_text(tab, encoding="utf-8")

    if preds:
        pr = []
        for p in preds:
            pr.append({"id": p["id"], "text": p.get("text", ""), "derived": ", ".join(str(x) for x in as_list(p.get("derived_from"))),
                       "stated": "yes" if p.get("stated_before_results") is True else "recon.",
                       "outcome": p.get("outcome", MISSING), "evidence": p.get("evidence") or p.get("evidence_marker", "--")})
        st = [p for p in preds if p.get("stated_before_results") is True]
        rc = [p for p in preds if p.get("stated_before_results") is not True]
        sc = env.get_template("tab_prediction_scorecard.tex.j2").render(
            predictions=pr, bottomrule=bottom, w={"text": 0.33, "derived": 0.15, "evidence": 0.2},
            n_total=len(preds), n_stated=len(st), n_recon=len(rc),
            n_stated_confirmed=sum(p.get("outcome") == "confirmed" for p in st),
            n_recon_confirmed=sum(p.get("outcome") == "confirmed" for p in rc))
        (a.out / "tab_predictions.tex").write_text(sc, encoding="utf-8")

    paras = []
    for g in gaps:
        if g.get("closure_text"):
            paras.append(str(g["closure_text"]).strip())
            continue
        v = VERDICT_STYLE.get(g.get("verdict", MISSING) or MISSING)[1]
        _, _, missing = compute_verdict(t, g)
        paras.append("% DRAFT generated from the trace: rewrite as prose before delivery\n"
                     f"\\paragraph{{{g['id']}: {v.lower()}.}} {g.get('short') or g.get('statement', '')} "
                     f"Missing for closed: {g.get('missing') or '; '.join(missing) or 'nothing'}. "
                     f"What would change the verdict: {g.get('would_change_it', MISSING)}.")
    (a.out / "gap_closure_text.tex").write_text("\n\n".join(paras) + "\n", encoding="utf-8")

    # ---- hypothesis thresholds and refutation conditions (C5), from hypotheses.yaml
    items = []
    for h in hyps:
        if miss(h.get("threshold")) and miss(h.get("refutation_condition")):
            continue
        tag = " (added in revision; applied as exploratory)" if h.get("threshold_added_in_revision") else ""
        items.append(f"\\item[{h['id']}{tag}] Threshold: {h.get('threshold', MISSING)}. "
                     f"Refuted if: {h.get('refutation_condition', MISSING)}.")
    if items:
        (a.out / "gtrp_thresholds.tex").write_text("\\begin{description}\n" + "\n".join(items) + "\n\\end{description}\n",
                                                  encoding="utf-8")

    # ---- preamble additions: only what the manuscript lacks
    pre = ["% gt-rp: definitions used by the gap-closure section"]
    libs = [l for l in ("patterns", "backgrounds", "arrows.meta") if not tex_has(tex, r"\\usetikzlibrary\{[^}]*" + re.escape(l))]
    if not tex_has(tex, r"\\usepackage(\[[^\]]*\])?\{tikz\}"):
        pre.append(r"\usepackage{tikz}")
    if libs:
        pre.append(r"\usetikzlibrary{" + ",".join(libs) + "}")
    if not tex_has(tex, r"\\usepackage(\[[^\]]*\])?\{[^}]*booktabs"):
        pre.append(r"\usepackage{booktabs}")
    if not tex_has(tex, r"\\newcolumntype\{L\}"):
        pre += [r"\usepackage{array}", r"\newcolumntype{L}[1]{>{\raggedright\arraybackslash}p{#1}}"]
    if not tex_has(tex, r"\\newcommand\{?\\cfull"):
        pre += [r"\newsavebox{\gtrpfullbox}\newsavebox{\gtrphalfbox}\newsavebox{\gtrpnonebox}",
                r"\newcommand{\gtrpcovbox}[1]{\tikz[baseline=0pt, line width=0.45pt]{\draw (0,0) rectangle (1.45ex,1.45ex); #1}}",
                r"\sbox{\gtrpnonebox}{\gtrpcovbox{}}",
                r"\sbox{\gtrphalfbox}{\gtrpcovbox{\draw (0,0) -- (1.45ex,1.45ex);}}",
                r"\sbox{\gtrpfullbox}{\gtrpcovbox{\draw (0,0) -- (1.45ex,1.45ex); \draw (0,1.45ex) -- (1.45ex,0);}}",
                r"\newcommand{\cfull}{\usebox{\gtrpfullbox}}\newcommand{\chalf}{\usebox{\gtrphalfbox}}\newcommand{\cnone}{\usebox{\gtrpnonebox}}"]
    for sem, okabe in (("Closed", "closed"), ("Partial", "partial"), ("Not", "not_closed")):
        if tex_has(tex, r"\\(?:definecolor|colorlet)\{gtrp" + sem + r"\}"):
            continue
        if palette.get(okabe):
            # the paper's colours may be defined after this block: map them at \begin{document}
            pre.append(rf"\AtBeginDocument{{\colorlet{{gtrp{sem}}}{{{palette[okabe]}}}}}")
        else:
            pre.append(rf"\definecolor{{gtrp{sem}}}{{HTML}}{{{OKABE_ITO[okabe]}}}")
    for i, c in enumerate(classes):
        if leafcol[c].startswith("gtrpClass") and not tex_has(tex, r"\\definecolor\{" + leafcol[c] + r"\}"):
            pre.append(rf"\definecolor{{{leafcol[c]}}}{{HTML}}{{{OKABE_CLASSES[i % len(OKABE_CLASSES)]}}}")
    (a.out / "gtrp_preamble.tex").write_text("\n".join(pre) + "\n", encoding="utf-8")

    print(json.dumps({"written": sorted(p.name for p in a.out.glob("*.tex")), "nodes": {c: len(v) for c, v in ids.items()},
                      "edges": len(edges), "dangling_edges": [list(e) for e in dangling],
                      "crossings_before": before, "crossings_after": after,
                      "missing_nodes": sorted(missing_keys)}, indent=1))
    return 0


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(HERE))
    raise SystemExit(main())
