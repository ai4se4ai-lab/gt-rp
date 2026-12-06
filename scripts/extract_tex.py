#!/usr/bin/env python3
"""A1. Extract the structure of a LaTeX manuscript for the GTRP audit.

  python extract_tex.py MAIN.tex --out gtrp/extract.json [--md gtrp/extract.md]
                        [--role sec:label=discussion ...]

Produces: section tree with labels and roles; claim sentences (abstract, introduction,
"Answer to RQ" paragraphs, discussion, conclusion) with their line, role, strength cues and
whether they sit inside a %<<marker>> block; all citation keys; all marker blocks with the
numbers inside; tables and figures with captions and labels; and prose sentences that carry
measured-looking numbers outside marker blocks (candidates for hard rule 2).

Offline, stdlib only. Never edits the manuscript.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import texutil as T  # noqa: E402

SEC_RE = re.compile(r"\\(part|chapter|section|subsection|subsubsection|paragraph)(\*?)\s*(?:\[[^\]]*\])?\{")
LEVEL = {"part": 0, "chapter": 0, "section": 1, "subsection": 2, "subsubsection": 3, "paragraph": 4}
ROLE_BY_TITLE = [
    ("gap_closure", r"gap[- ]closure"),
    ("intro", r"introduction"),
    ("threats", r"threats|limitations|validity"),
    ("discussion", r"discussion|implications|lessons"),
    ("conclusion", r"conclusion|concluding|summary and outlook|final remarks"),
    ("related", r"related work|background and related|state of the art"),
    ("results", r"results|findings|evaluation results"),
    ("design", r"study design|experimental (?:design|setup)|methodology|evaluation design|research method"),
    ("approach", r"approach|method\b|design of|architecture|system overview"),
    ("background", r"background|preliminaries"),
]
CLAIM_ROLES = {"abstract", "intro", "rq_answer", "discussion", "conclusion", "gap_closure"}
CUES = {
    "absolute": r"\b(guarantee[sd]?|ensures?|ensured|eliminat\w+|prevents?|prevented|immune|impossible|prove[sn]?|solv\w+|closes|closed|always|never|all|every|none|complete(?:ly)?|fully|entirely|cannot)\b",
    "strong": r"\b(blocks?|blocked|stops?|stopped|defeats?|defeated|held|holds|withst\w+|protects?|protected|outperform\w*|beats?|confirm\w*|demonstrat\w+|shows?|showed|establish\w*|supported)\b",
    "moderate": r"\b(reduc\w+|improv\w+|mitigat\w+|lower\w*|narrow\w*|fewer|more than|less than|cut|helps?|helped)\b",
}
CLAIM_TRIGGER = re.compile("|".join(CUES.values()) + r"|\d+(?:\.\d+)?\s*\\?%", re.I)


def section_tree(lines: list[T.Line], role_override: dict[str, str]) -> list[dict]:
    secs: list[dict] = []
    full = "\n".join(T.strip_comment(ln.text) for ln in lines)
    offsets, pos = [], 0
    for ln in lines:
        offsets.append(pos)
        pos += len(T.strip_comment(ln.text)) + 1

    def line_of(ix: int) -> int:
        lo, hi = 0, len(offsets) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if offsets[mid] <= ix:
                lo = mid
            else:
                hi = mid - 1
        return lo + 1

    for m in SEC_RE.finditer(full):
        kind = m.group(1)
        title_end = T.match_brace(full, m.end() - 1)
        title = full[m.end():title_end]
        after = full[title_end + 1:title_end + 300]
        lab = re.match(r"\s*\\label\{([^}]+)\}", after)
        secs.append({"kind": kind, "level": LEVEL[kind], "title": T.plain(title), "label": lab.group(1) if lab else None,
                     "line": line_of(m.start())})
    # end lines and roles (inherit from the enclosing section)
    for i, s in enumerate(secs):
        nxt = next((t["line"] for t in secs[i + 1:] if t["level"] <= s["level"]), len(lines) + 1)
        s["end"] = nxt - 1
    stack: list[dict] = []      # enclosing sections
    top = min((s["level"] for s in secs), default=1)
    for s in secs:
        while stack and stack[-1]["level"] >= s["level"]:
            stack.pop()
        role = None
        if s["label"] and s["label"] in role_override:
            role = role_override[s["label"]]
        elif s["level"] == top or not stack:
            # titles decide roles only at the top level; deeper levels inherit
            for r, pat in ROLE_BY_TITLE:
                if re.search(pat, s["title"], re.I):
                    role = r
                    break
        if role is None:
            role = stack[-1]["role"] if stack else "body"
        s["role"] = role
        stack.append(s)
    return secs


def find_abstract(lines: list[T.Line]) -> tuple[int, int] | None:
    text = [ln.text for ln in lines]
    for i, t in enumerate(text):
        if re.search(r"\\begin\{abstract\}", t):
            for j in range(i, len(text)):
                if re.search(r"\\end\{abstract\}", text[j]):
                    return i + 1, j + 1
        m = re.search(r"\\abstract\s*\{", T.strip_comment(t))
        if m and "\\newcommand" not in t:
            blob = "\n".join(T.strip_comment(x) for x in text[i:i + 200])
            k = blob.find("{", blob.find("\\abstract"))
            e = T.match_brace(blob, k)
            return i + 1, i + 1 + blob[:e].count("\n")
    return None


CODE_ENVS = r"lstlisting|verbatim|minted|algorithmic|algorithm|tikzpicture|equation|align|displaymath"


def code_lines(lines: list[T.Line]) -> set[int]:
    """Lines inside listings, algorithms, TikZ and display math (not prose)."""
    out, env = set(), None
    for ln in lines:
        code = T.strip_comment(ln.text)
        if env is None:
            m = re.search(r"\\begin\{(" + CODE_ENVS + r")\*?\}", code)
            if m:
                env = m.group(1)
        if env is not None:
            out.add(ln.n)
            if re.search(r"\\end\{" + env + r"\*?\}", code):
                env = None
    return out


def floats(lines: list[T.Line]) -> list[dict]:
    out, cur = [], None
    for ln in lines:
        code = T.strip_comment(ln.text)
        m = re.search(r"\\begin\{(figure|table|sidewaystable|sidewaysfigure)\*?\}", code)
        if m and cur is None:
            cur = {"env": m.group(1), "start": ln.n, "text": []}
        if cur is not None:
            cur["text"].append(code)
            if re.search(r"\\end\{" + cur["env"] + r"\*?\}", code):
                blob = "\n".join(cur["text"])
                k = blob.find("\\caption")
                cap = T.brace_arg(blob, k + len("\\caption"))[0] if k >= 0 else ""
                labs = re.findall(r"\\label\{([^}]+)\}", blob)
                out.append({"env": cur["env"], "start": cur["start"], "end": ln.n, "label": labs[0] if labs else None,
                            "caption": T.plain(cap)[:400], "markers": re.findall(r"%<<([\w\-:.]+)>>", "\n".join(
                                x.text for x in lines[cur["start"] - 1:ln.n]))})
                cur = None
    return out


def paragraphs(lines: list[T.Line], start: int, end: int, skip: set[int]):
    """Yield (first_line, text) paragraphs of prose between start and end (inclusive)."""
    buf, first = [], None
    for ln in lines[start - 1:end]:
        if ln.n in skip:
            if buf:
                yield first, " ".join(buf)
                buf, first = [], None
            continue
        code = T.strip_comment(ln.text).strip()
        if not code:
            if buf:
                yield first, " ".join(buf)
                buf, first = [], None
            continue
        if first is None:
            first = ln.n
        buf.append(code)
    if buf:
        yield first, " ".join(buf)


def strength(sent: str) -> dict:
    p = T.plain(sent)
    hits = {k: sorted({m.group(0).lower() for m in re.finditer(v, p, re.I)}) for k, v in CUES.items()}
    return {k: v for k, v in hits.items() if v}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tex", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--md", type=Path, help="optional human-readable summary")
    ap.add_argument("--role", action="append", default=[], help="override a section's role: sec:label=role")
    a = ap.parse_args()

    lines = T.expand(a.tex)
    overrides = dict(r.split("=", 1) for r in a.role)
    secs = section_tree(lines, overrides)
    blocks = T.marker_blocks(lines)
    inside = T.marker_line_set(blocks)
    fl = floats(lines)
    float_lines = {n for f in fl for n in range(f["start"], f["end"] + 1)} | code_lines(lines)
    abstract = find_abstract(lines)
    doc_start = next((ln.n for ln in lines if "\\begin{document}" in ln.text), 1)
    bib_start = next((ln.n for ln in lines if re.search(r"\\bibliography\{|\\begin\{thebibliography\}|\\printbibliography|\\backmatter", ln.text)), len(lines))

    def role_at(n: int) -> tuple[str, str | None]:
        if abstract and abstract[0] <= n <= abstract[1]:
            return "abstract", "abstract"
        best = None
        for s in secs:
            if s["line"] <= n <= s["end"] and (best is None or s["level"] >= best["level"]):
                best = s
        return (best["role"], best["label"] or best["title"]) if best else ("front", None)

    sentences, bare = [], []
    sid = 0
    # Treat each section body plus the abstract as prose regions; skip floats and the preamble.
    for first, para in paragraphs(lines, doc_start, bib_start, float_lines):
        role, loc = role_at(first)
        is_answer = bool(re.search(r"\\(?:textbf|paragraph|emph)\{\s*Answer to RQ", para))
        for sent in T.split_sentences(para):
            sid += 1
            # approximate line: first line whose code contains the sentence's first 25 chars
            probe = sent[:25]
            ln_no = first
            for ln in lines[first - 1:min(first + 60, len(lines))]:
                if probe and probe in T.strip_comment(ln.text):
                    ln_no = ln.n
                    break
            r = "rq_answer" if is_answer and role in ("results", "body", "design") else role
            rec = {"id": f"S{sid:04d}", "line": ln_no, "file": lines[ln_no - 1].file, "src_line": lines[ln_no - 1].src_n,
                   "role": r, "loc": loc, "marker": inside.get(ln_no), "text": sent}
            if r in CLAIM_ROLES and CLAIM_TRIGGER.search(T.plain(sent)):
                rec["cues"] = strength(sent)
                rec["numbers"] = T.measured_numbers(sent)
                sentences.append(rec)
            nums = T.measured_numbers(sent)
            if nums and not inside.get(ln_no) and r not in ("related", "front"):
                bare.append({"id": rec["id"], "line": ln_no, "role": r, "loc": loc, "numbers": nums, "text": sent[:300]})

    # commented-out prose in claim sections: a caveat or a negative result may have been hidden
    commented, run = [], []
    def flush():
        txt = " ".join(x.text.lstrip()[1:].strip() for x in run)
        if run and len(re.findall(r"[A-Za-z]{2,}", txt)) >= 25:
            role = role_at(run[0].n)[0]
            if role in CLAIM_ROLES:
                commented.append({"line": run[0].n, "role": role, "words": len(txt.split()), "text": txt[:400]})
    for ln in lines[doc_start:bib_start]:
        st = ln.text.lstrip()
        if st.startswith("%") and not st.startswith("%%") and not T.MARK_OPEN.search(st) and not st.startswith("%<</"):
            run.append(ln)
        else:
            flush()
            run = []
    flush()

    cites = []
    for ln in lines:
        for k in T.cite_keys(T.strip_comment(ln.text)):
            cites.append({"key": k, "line": ln.n})
    labels = [{"label": m, "line": ln.n} for ln in lines for m in re.findall(r"\\label\{([^}]+)\}", T.strip_comment(ln.text))]
    for b in blocks:
        b["numbers"] = T.measured_numbers(b["body"])[:200]
        b["n_numbers"] = len(T.measured_numbers(b["body"]))
        b["role"] = role_at(b["start"])[0]
        b["empty"] = not b["body"].strip()
        b["body"] = b["body"][:2000]
    bibs = []
    for ln in lines:
        for m in re.findall(r"\\(?:bibliography|addbibresource)\{([^}]+)\}", T.strip_comment(ln.text)):
            bibs += [x.strip() if x.strip().endswith(".bib") else x.strip() + ".bib" for x in m.split(",")]

    out = {
        "tex": str(a.tex), "n_lines": len(lines), "files": sorted({ln.file for ln in lines}),
        "abstract": abstract, "sections": secs, "labels": labels, "floats": fl, "markers": blocks,
        "cites": cites, "cite_keys": sorted({c["key"] for c in cites}), "bib_files": bibs,
        "claim_sentences": sentences, "bare_numbers": bare, "commented_prose": commented,
        "summary": {"sections": len(secs), "claim_sentences": len(sentences), "markers": len(blocks),
                    "empty_markers": sum(b["empty"] for b in blocks), "cite_keys": len({c["key"] for c in cites}),
                    "floats": len(fl), "bare_number_sentences": len(bare), "commented_prose": len(commented),
                    "claims_by_role": dict(Counter(s["role"] for s in sentences))},
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    if a.md:
        md = [f"# Extraction of `{a.tex}`", "", "```", json.dumps(out["summary"], indent=1), "```", "", "## Sections", ""]
        md += [f"- {'  ' * (s['level'] - 1)}L{s['line']} `{s['label']}` **{s['title']}** ({s['role']})" for s in secs if s["level"] <= 3]
        md += ["", "## Claim sentences", "", "| ID | Line | Role | Marker | Cues | Sentence |", "|---|---|---|---|---|---|"]
        for s in sentences:
            cue = "; ".join(f"{k}: {', '.join(v)}" for k, v in s.get("cues", {}).items())
            md.append(f"| {s['id']} | {s['line']} | {s['role']} | {s['marker'] or ''} | {cue} | {T.plain(s['text'])[:220].replace('|', '/')} |")
        md += ["", "## Measured-looking numbers outside marker blocks", "", "| Line | Role | Numbers | Sentence |", "|---|---|---|---|"]
        md += [f"| {b['line']} | {b['role']} | {', '.join(b['numbers'])} | {T.plain(b['text'])[:160].replace('|', '/')} |" for b in bare]
        md += ["", "## Marker blocks", "", "| Name | Lines | Role | Numbers | Empty |", "|---|---|---|---|---|"]
        md += [f"| {b['name']} | {b['start']}–{b['end']} | {b['role']} | {b['n_numbers']} | {b['empty']} |" for b in blocks]
        a.md.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(out["summary"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
