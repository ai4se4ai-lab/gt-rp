#!/usr/bin/env python3
"""A4 / C6 / C8. Flag claim sentences whose wording is stronger than their linked evidence.

  python claim_strength.py --extract gtrp/extract.json --trace gtrp/trace
                           [--json gtrp/claims.json] [--md gtrp/claims.md] [--strict] [--all]

For each claim sentence (extract_tex.py) the script finds the trace claims it states
(claims[].match regexes; a sentence may state several), takes the *weakest* licence among
them, and compares it with the strength of the sentence's verbs and quantifiers:

  tier 3 absolute  guarantees, ensures, eliminates, prevents, closes, solves, all, every, never …
  tier 2 strong    blocks, stops, defeats, held, protects, outperforms, shows, confirms …
  tier 1 moderate  reduces, improves, mitigates, lowers, narrows …

Licence = min(verdict ceiling, epistemic ceiling), see references/verdict_rules.md and
references/epistemic_status.md:
  closed 3 · closed_under_assumptions 3 if the sentence states a condition, else 2 ·
  partially_closed 1 · not_closed / untested / not_targeted 0 (no success verbs)
  BY-CONSTRUCTION, PROVEN 3 with a condition, else 2 · MEASURED-CONFIRMATORY 3 ·
  MEASURED-EXPLORATORY 2 and must carry an exploratory label · ARGUED 1.

Negated cues ("does not eliminate", "no … guarantees") do not count. A sentence that states a
claim whose licence is 0 (verdict untested, not closed, not targeted) is flagged unless it is
hedged or negated ("may", "whether", "cannot show", "did not" …), even without strong words; a
hedged sentence about such a claim is a disclosure and is not tier-checked. Sentences that name a
gap or claim but match no regex are reported as unlinked when they carry tier-3 words.
Waivers: trace/claim_waivers.yaml [{match: substring, reason: ...}].
Exit 1 with --strict if anything is flagged.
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

TIERS = {
    3: r"guarantee[sd]?|ensures?|ensured|eliminat\w+|prevents?|prevented|immune|impossible|proves?|proven|solv\w+|"
       r"closes|closed|entirely|completely|fully",
    2: r"blocks?|blocked|stops?|stopped|defeats?|defeated|held|withst\w+|protects?|protected|outperform\w*|beats?|"
       r"confirm\w*|demonstrat\w+|shows?|showed|establish\w*",
    1: r"reduc\w+|improv\w+|mitigat\w+|lower\w*|narrow\w*|cut|helps?|helped",
}
# universal quantifiers: tier 3 when unscoped, tier 2 when the sentence states its scope or a bound
QUANT = r"\ball\b|\bnone\b|\bevery\b|\balways\b|\bnever\b|\bno attack\w*|\b0\.0\s*\\?%"
BOUND = re.compile(r"\b(?:upper bound|lower bound|interval|CI|at most|bound of)\b", re.I)
# verdict vocabulary is a label, not a strength claim (references/verdict_rules.md)
VERDICT_TERMS = re.compile(r"\b(?:closed under assumptions|partially closed|not closed|untested|not targeted|"
                           r"closed by the rules|is closed only)\b", re.I)
NEG = re.compile(r"\b(?:not|no|never|cannot|can't|doesn't|does not|did not|didn't|nor|without|neither|fails? to|unable to)\b"
                 r"(?:\W+\w+){0,3}\W*$", re.I)
COND = re.compile(r"\b(?:under|assum\w+|provided|if|when|within|on (?:our|the) \w+|for (?:our|the) \w+|"
                  r"in our|in the (?:suite|sample|study|experiments?|runs?|benchmark|subjects?)|on internal|by construction|"
                  r"exploratory|post[- ]hoc|as long as|given)\b", re.I)
EXPLOR = re.compile(r"\b(?:exploratory|post[- ]hoc|added in revision|not pre-?registered|outside the pre-?registration|"
                    r"chosen after the results|after (?:seeing )?the results)\b", re.I)
HEDGE = re.compile(r"\b(?:may|might|could|whether|untested|not (?:shown|tested|established)|cannot (?:show|tell)|"
                   r"does not (?:show|test|establish)|did not|do not|is not|was not|were not|no evidence|if)\b", re.I)
VERDICT_CEIL = {"closed": 3, "closed_under_assumptions": 3, "partially_closed": 1, "not_closed": 0, "untested": 0,
                "not_targeted": 0}
WEAKER = [  # tier-3/2 words → proposed replacements (the author edits the result)
    (r"\bguarantees?\b", "enforces"), (r"\bguaranteed\b", "enforced"), (r"\bensures\b", "is designed to ensure"),
    (r"\beliminat(es|ed)\b", r"reduc\1"), (r"\bprevents\b", "blocked, in our runs,"), (r"\bcloses\b", "narrows"),
    (r"\bsolves\b", "addresses"), (r"\bevery attack\b", "every tested attack"),
    (r"\bheld\b", "held in our runs"), (r"\bstops\b", "stopped, in our runs,"), (r"\bshows\b", "suggests"),
    (r"\bdemonstrates\b", "indicates"), (r"\bconfirms\b", "is consistent with"),
]


def tier_hits(text: str) -> list[tuple[int, str]]:
    p = VERDICT_TERMS.sub(" ", T.plain(text))
    scoped = bool(COND.search(p) or BOUND.search(p))
    hits = []
    for tier, pat in TIERS.items():
        for m in re.finditer(r"\b(?:" + pat + r")\b", p, re.I):
            if NEG.search(p[:m.start()]):
                continue
            hits.append((tier, m.group(0)))
    for m in re.finditer(QUANT, p, re.I):
        if not NEG.search(p[:m.start()]):
            hits.append((2 if scoped else 3, m.group(0)))
    return hits


def licence(claim: dict, gap: dict | None, sentence: str) -> tuple[int, str]:
    cond = bool(COND.search(T.plain(sentence)))
    v = claim.get("verdict") or (gap or {}).get("verdict")   # a claim may carry its own (verdict_parts)
    vc = VERDICT_CEIL.get(v, 3) if v and v != "MISSING" else 3
    if v == "closed_under_assumptions" and not cond:
        vc = 2
    es = claim.get("epistemic_status")
    ec = {"BY-CONSTRUCTION": 3 if cond else 2, "PROVEN": 3 if cond else 2, "MEASURED-CONFIRMATORY": 3,
          "MEASURED-EXPLORATORY": 2, "ARGUED": 1}.get(es, 3)
    why = f"verdict={v or 'none'} (≤{vc}), status={es or 'none'} (≤{ec}), condition={'yes' if cond else 'no'}"
    return min(vc, ec), why


def propose(sentence: str, claim: dict, gap: dict | None, ceiling: int) -> str:
    """A starting point for the rewrite; the author (or Claude) must edit it."""
    s = sentence
    by_constr = claim.get("epistemic_status") in ("BY-CONSTRUCTION", "PROVEN")
    if not by_constr:          # measured or argued claims: weaken the verbs
        for pat, rep in WEAKER:
            s = re.sub(pat, rep, s, count=1)
    conds = []
    asm = [a for a in (claim.get("assumptions") or []) if a != "MISSING"]
    if asm:
        conds.append("under " + ", ".join(asm))
    if gap and gap.get("verdict") in ("closed_under_assumptions",) and gap.get("missing_short"):
        conds.append(gap["missing_short"])
    if claim.get("epistemic_status") == "MEASURED-EXPLORATORY" and not EXPLOR.search(s):
        s = "In an exploratory analysis, " + s[0].lower() + s[1:]
    if ceiling == 0:
        v = claim.get("verdict") or (gap or {}).get("verdict")
        return f"[rewrite: claim {claim.get('id')} is {v}; state what was not shown] " + s
    if by_constr and conds:
        conds[0] = "by construction, " + conds[0]
    if conds and not COND.search(T.plain(s)):
        s = s.rstrip(". ") + " (" + "; ".join(conds) + ")."
    return s


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--extract", type=Path, required=True)
    ap.add_argument("--trace", type=Path, required=True)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--md", type=Path)
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--all", action="store_true", help="also list sentences that pass")
    a = ap.parse_args()

    ex = json.loads(a.extract.read_text(encoding="utf-8"))
    load = lambda n: (yaml.safe_load((a.trace / f"{n}.yaml").read_text()) if (a.trace / f"{n}.yaml").exists() else None) or []
    claims, gaps = load("claims"), {g["id"]: g for g in load("gaps")}
    waivers = load("claim_waivers")
    compiled = [(c, [re.compile(p, re.I) for p in (c.get("match") or [])]) for c in claims]

    flagged, passed, unlinked = [], [], []
    for s in ex["claim_sentences"]:
        text, ptext = s["text"], T.plain(s["text"])
        if any(w.get("match", "\x00") in text or w.get("match", "\x00") in ptext for w in waivers):
            continue
        hits = tier_hits(text)
        top = max((h[0] for h in hits), default=0)
        linked = [c for c, pats in compiled if any(p.search(text) or p.search(ptext) for p in pats)]
        if not linked:
            if top >= 3 and s["role"] in ("abstract", "intro", "conclusion", "rq_answer"):
                unlinked.append({**s, "tier": top, "hits": [h[1] for h in hits]})
            continue
        lic = []
        for c in linked:
            g = gaps.get(c.get("gap")) if c.get("gap") else None
            ceil, why = licence(c, g, text)
            lic.append((ceil, why, c, g))
        ceil, why, c, g = min(lic, key=lambda x: x[0])
        rec = {"sentence": s["id"], "line": s["line"], "role": s["role"], "marker": s.get("marker"),
               "claim": c["id"], "claims": [x["id"] for x in linked], "gap": c.get("gap"),
               "tier": top, "ceiling": ceil, "hits": sorted({h[1] for h in hits if h[0] > ceil}), "why": why,
               "text": text}
        needs_label = c.get("epistemic_status") == "MEASURED-EXPLORATORY" and not EXPLOR.search(ptext)
        asserts_open = ceil == 0 and not HEDGE.search(ptext)     # an untested/refuted claim stated as fact
        discloses = ceil == 0 and not asserts_open                # "G1 … is untested, because …": a disclosure
        if (top > ceil and not discloses) or needs_label or asserts_open:
            rec["reason"] = ("states an untested or refuted claim as fact" if asserts_open and top <= ceil else
                             "missing exploratory label" if needs_label and top <= ceil else
                             f"tier {top} > licence {ceil}")
            rec["proposal"] = propose(text, c, g, ceil)
            if s.get("marker"):
                rec["note"] = f"sentence is generated: change the generator of %<<{s['marker']}>>, not the .tex"
            flagged.append(rec)
        else:
            passed.append(rec)

    out = {"flagged": flagged, "unlinked_absolute": unlinked, "passed": passed if a.all else len(passed)}
    if a.json:
        a.json.parent.mkdir(parents=True, exist_ok=True)
        a.json.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    if a.md:
        L = ["# Claim-strength scan", "", f"Flagged: **{len(flagged)}**. Unlinked tier-3 sentences: {len(unlinked)}. "
             f"Passed: {len(passed)}.", "", "## Flagged", ""]
        for f in flagged:
            L += [f"### L{f['line']} ({f['role']}) → {', '.join(f['claims'])} / {f['gap'] or '-'}", "",
                  f"- Reason: {f['reason']} — words: {', '.join(f['hits']) or '-'}; {f['why']}",
                  f"- Text: {T.plain(f['text'])}", f"- Proposed: {T.plain(f['proposal'])}"]
            if f.get("note"):
                L.append(f"- Note: {f['note']}")
            L.append("")
        L += ["## Unlinked sentences with absolute wording (link them in claims.yaml or waive)", ""]
        L += [f"- L{u['line']} ({u['role']}; {', '.join(u['hits'])}): {T.plain(u['text'])[:220]}" for u in unlinked]
        a.md.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(json.dumps({"flagged": len(flagged), "unlinked_absolute": len(unlinked), "passed": len(passed)}))
    return 1 if (a.strict and flagged) else 0


if __name__ == "__main__":
    raise SystemExit(main())
