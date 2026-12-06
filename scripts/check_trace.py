#!/usr/bin/env python3
"""A3 / A6 / C8. Check the trace for completeness and consistency, compute provisional verdicts.

  python check_trace.py --trace gtrp/trace [--extract gtrp/extract.json]
                        [--claims gtrp/claims.json] [--json gtrp/check.json] [--md gtrp/check.md]
                        [--strict]

Reports:
  TRACE-xx  integrity errors: unknown IDs, dangling links, invalid enum values, unknown labels.
  AUD-xx    protocol findings, one per failed check and node, with stage, severity, fix class.
            AUD numbers are stable: trace/aud_ids.yaml keeps key → number across runs.
  verdicts  the verdict computed from the evidence conditions (references/verdict_rules.md)
            next to the verdict recorded in gaps.yaml.
  questions pre-filled answers to the reviewer question bank (Q1–Q24) where the trace decides.

--strict (Mode C gate) exits 1 unless: no integrity errors; every AUD finding has a
disposition `resolved` or `disclosed` whose `loc` is a label in the manuscript, or `waived`
with a `note` giving the reason (false positives, design parameters); every
targeted gap's recorded verdict equals the computed one (or has `verdict_override_reason`);
and, if --claims is given, claim_strength.py flagged nothing.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

MISSING = "MISSING"
VERDICTS = ["closed", "closed_under_assumptions", "partially_closed", "not_closed", "untested", "not_targeted"]
VERDICT_LABEL = {"closed": "Closed", "closed_under_assumptions": "Closed under assumptions",
                 "partially_closed": "Partially closed", "not_closed": "Not closed", "untested": "Untested",
                 "not_targeted": "Not targeted", MISSING: "MISSING"}
ENUMS = {
    ("gaps", "status"): {"targeted", "partially_targeted", "not_targeted"},
    ("gaps", "verdict"): set(VERDICTS),
    ("gaps", "kind"): {"field_gap", "design_difference", "knowledge_gap"},
    ("gaps", "confidence"): {"high", "medium", "low"},
    ("claims", "epistemic_status"): {"BY-CONSTRUCTION", "PROVEN", "MEASURED-CONFIRMATORY", "MEASURED-EXPLORATORY", "ARGUED"},
    ("hypotheses", "outcome"): {"supported", "supported_with_qualification", "partially_supported", "refuted", "untested"},
    ("predictions", "outcome"): {"confirmed", "refuted", "untested"},
    ("subjects", "kind"): {"internal", "external", "held_out"},
}
# (file, field) → file whose IDs the field references
LINKS = [
    ("taxonomy", "requirements", "requirements"), ("requirements", "derived_from", "taxonomy"),
    ("gaps", "requirements", "requirements"), ("mechanisms", "gaps", "gaps"), ("mechanisms", "properties", "properties"),
    ("mechanisms", "predictions", "predictions"), ("properties", "requirement", "requirements"),
    ("properties", "mechanisms", "mechanisms"), ("assumptions", "guarantees", "claims"), ("claims", "gap", "gaps"),
    ("claims", "mechanisms", "mechanisms"), ("claims", "properties", "properties"), ("claims", "assumptions", "assumptions"),
    ("claims", "hypotheses", "hypotheses"), ("hypotheses", "gaps", "gaps"), ("hypotheses", "mechanisms", "mechanisms"),
    ("hypotheses", "subjects", "subjects"), ("hypotheses", "primary_metric", "metrics"),
    ("predictions", "mechanism", "mechanisms"), ("experiments", "subjects", "subjects"),
    ("baselines", "represents_gaps", "gaps"), ("subjects", "leaves", "taxonomy"),
]
LIST_FILES = ["taxonomy", "requirements", "gaps", "mechanisms", "properties", "assumptions", "claims", "hypotheses",
              "predictions", "metrics", "experiments", "baselines", "subjects"]


def miss(x) -> bool:
    return x is None or x == MISSING or x == "" or x == []


def as_list(x) -> list:
    if miss(x):
        return []
    return x if isinstance(x, list) else [x]


def falsy(x) -> bool:
    return miss(x) or x is False or str(x).lower() in ("false", "no", "none", "failed")


def fingerprint(text: str, n: int = 5) -> str:
    """Stable, readable key for a sentence: its first n words. Line numbers shift when the paper
    is revised; a finding about an unchanged sentence keeps its AUD number and disposition."""
    return "-".join(re.findall(r"[a-z]+", re.sub(r"\\[a-zA-Z]+", " ", text.lower()))[:n]) or "empty"


class Trace:
    def __init__(self, d: Path):
        self.dir = d
        self.meta = self._load("meta") or {}
        self.evidence = self._load("evidence") or {}
        for f in LIST_FILES:
            setattr(self, f, self._load(f) or [])
        disp = self._load("dispositions") or {}
        if isinstance(disp, list):   # build_trace merge stores ID-keyed maps as lists with `id`
            disp = {str(x["id"]): {k: v for k, v in x.items() if k != "id"} for x in disp if isinstance(x, dict) and "id" in x}
        self.dispositions = disp
        self.by = {f: {n["id"]: n for n in getattr(self, f) if isinstance(n, dict) and "id" in n} for f in LIST_FILES}

    def _load(self, name):
        p = self.dir / f"{name}.yaml"
        return yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else None

    def hyps_for_gap(self, g: str) -> list[dict]:
        out = [h for h in self.hypotheses if g in as_list(h.get("gaps"))]
        for c in self.claims:
            if c.get("gap") == g:
                out += [self.by["hypotheses"][h] for h in as_list(c.get("hypotheses")) if h in self.by["hypotheses"]]
        seen, uniq = set(), []
        for h in out:
            if h["id"] not in seen:
                seen.add(h["id"])
                uniq.append(h)
        return uniq

    def mechs_for_gap(self, g: str) -> list[dict]:
        out = {m["id"]: m for m in self.mechanisms if g in as_list(m.get("gaps"))}
        for c in self.claims:
            if c.get("gap") == g:
                for mid in as_list(c.get("mechanisms")):
                    if mid in self.by["mechanisms"]:
                        out[mid] = self.by["mechanisms"][mid]
        return list(out.values())

    def claims_for_gap(self, g: str) -> list[dict]:
        return [c for c in self.claims if c.get("gap") == g]


# ---------------------------------------------------------------- verdicts
def derive_conditions(t: Trace, g: dict) -> dict[str, str]:
    """Evidence conditions from the trace; recorded values in gaps.yaml win over derived ones."""
    hyps = t.hyps_for_gap(g["id"])
    mechs = [m for m in t.mechs_for_gap(g["id"]) if not m.get("substrate")]
    claims = t.claims_for_gap(g["id"])
    d: dict[str, str] = {}
    sup = [h for h in hyps if h.get("outcome") in ("supported", "supported_with_qualification")]
    if any(h.get("outcome") in ("refuted",) for h in hyps) or any(
            not miss(h.get("threshold")) and h.get("outcome") == "partially_supported" for h in hyps):
        d["thr"] = "no"
    elif any(not miss(h.get("threshold")) and h.get("preregistered") not in (False, MISSING) and
             not h.get("threshold_added_in_revision") for h in sup):
        d["thr"] = "yes"
    elif sup:
        d["thr"] = "partial"
    else:
        d["thr"] = "no"
    kinds = {t.by["subjects"].get(s, {}).get("kind") for h in sup for s in as_list(h.get("subjects"))}
    d["ext"] = "yes" if kinds & {"external", "held_out"} else "no"
    pcs = [h.get("positive_control") for h in hyps if h.get("positive_control") != "not_applicable"]
    d["pos"] = "yes" if pcs and all(not falsy(p) for p in pcs) else ("partial" if any(not falsy(p) for p in pcs) else "no")
    if mechs:
        abl = [m for m in mechs if not falsy(m.get("ablation")) and m.get("ablation") != "not_ablated"]
        conf = [m for m in abl if all(t.by["predictions"].get(p, {}).get("outcome") == "confirmed"
                                      for p in as_list(m.get("predictions"))) and as_list(m.get("predictions"))]
        d["abl"] = "yes" if len(conf) == len(mechs) else ("partial" if abl else "no")
    else:
        d["abl"] = "no"
    asm_ids = [a for c in claims for a in as_list(c.get("assumptions"))]
    if not asm_ids:
        d["asm"] = "no"
    else:
        nodes = [t.by["assumptions"].get(a, {}) for a in asm_ids]
        if all(n.get("stated_in_paper") is True and not falsy(n.get("violation_examined")) for n in nodes):
            d["asm"] = "yes"
        else:
            d["asm"] = "partial"
    rec = g.get("evidence_conditions") or {}
    for k in ("thr", "ext", "pos", "abl", "asm"):
        if not miss(rec.get(k)):
            d[k] = str(rec[k]).lower() if not isinstance(rec[k], bool) else ("yes" if rec[k] else "no")
    return d


def compute_verdict(t: Trace, g: dict) -> tuple[str, dict, list[str]]:
    if g.get("status") == "not_targeted":
        return "not_targeted", {}, []
    c = derive_conditions(t, g)
    fl = g.get("flags") or {}
    hyps = t.hyps_for_gap(g["id"])
    names = {"thr": {"partial": "no numeric pre-specified threshold (effect present)", "no": "threshold missed or hypothesis refuted"},
             "ext": {"partial": "external evidence for part of the claim only", "no": "no external or held-out subjects"},
             "pos": {"partial": "positive control for part of the stressors only", "no": "no positive control"},
             "abl": {"partial": "ablation reopens the gap for some mechanisms only", "no": "no ablation of the responsible mechanism"},
             "asm": {"partial": "assumptions stated but their violation not (fully) examined", "no": "assumptions not stated"}}
    missing = [names[k].get(v, names[k]["no"]) for k, v in c.items() if v != "yes"]
    if fl.get("untested") or any(h.get("outcome") == "untested" for h in hyps):
        return "untested", c, missing
    if fl.get("refuted") or any(h.get("outcome") == "refuted" for h in hyps):
        return "not_closed", c, missing
    if fl.get("subset") or c["thr"] == "no":
        return "partially_closed", c, missing
    if all(v == "yes" for v in c.values()):
        return "closed", c, []
    return "closed_under_assumptions", c, missing


# ---------------------------------------------------------------- checks
CHECKS: list[dict] = []


def check(key, stage, severity, title, fix_class, effort, why, fix):
    def deco(fn):
        CHECKS.append(dict(key=key, stage=stage, severity=severity, title=title, fix_class=fix_class, effort=effort,
                           why=why, fix=fix, fn=fn))
        return fn
    return deco


@check("S1.truncation", "1, 1.4", "minor", "Search truncated without a sliced re-query", "NEW-HUMAN-WORK", "1–3 days",
       "A truncated source biases the corpus toward what the source ranks first.",
       "Re-query in slices until no slice hits the cap (Stage 1.4); until then disclose in threats.")
def _c1(t):
    for lim in as_list(t.evidence.get("limitations")):
        if falsy(lim.get("sliced_requery")):
            yield lim.get("id", "L?"), (as_list(lim.get("disclosed_at")) or [MISSING])[0], lim.get("text", "")


@check("S2.agreement", "2", "major", "No inter-rater agreement for the taxonomy", "NEW-HUMAN-WORK", "1–2 weeks",
       "Without a second rater the taxonomy may reflect one person's reading; a methodologist will ask for κ.",
       "Run the blind validation with a second rater and report κ or α per dimension; until then disclose prominently.")
def _c2(t):
    tx = t.evidence.get("taxonomy") or {}
    if tx.get("applicable") is False:      # the paper builds no taxonomy
        return
    raters = tx.get("raters")
    if miss(tx.get("agreement")) or (isinstance(raters, int) and raters < 2):
        extra = f"raters={raters}, llm_assisted={tx.get('llm_assisted')}"
        if tx.get("agreement_proxy"):
            extra += f"; proxy: {tx['agreement_proxy']}"
        yield "taxonomy", tx.get("manuscript_loc", MISSING), extra


@check("S2.holdout", "2", "minor", "No hold-out completeness test of the taxonomy", "NEW-HUMAN-WORK", "2–4 days",
       "A taxonomy built and checked on the same studies cannot show it is complete.",
       "Classify studies not used to build it (e.g. newest, or another index) and report how many need a new leaf.")
def _c3(t):
    tx = t.evidence.get("taxonomy") or {}
    if tx and tx.get("applicable") is not False and miss(tx.get("holdout_test")):
        yield "taxonomy", tx.get("manuscript_loc", MISSING), ""


@check("S3.independence", "3", "minor", "Requirement not solution-independent", "TEXT", "< 1 hour",
       "A requirement phrased in terms of the proposed mechanism makes the gap analysis circular.",
       "Restate the requirement in terms of the property, not the mechanism.")
def _c4(t):
    for r in t.requirements:
        if r.get("solution_independent") is False:
            yield r["id"], r.get("manuscript_loc", MISSING), ""


@check("S3.fixed", "3", "minor", "Requirements not shown to be fixed before the design", "TEXT", "< 1 hour",
       "If requirements were written after the design, they may be fitted to it.",
       "State when the requirements were fixed (and cite the dated artefact), or state that they were derived alongside the design.")
def _c5(t):
    bad = [r["id"] for r in t.requirements if falsy(r.get("fixed_before_design"))]
    if bad:
        yield ",".join(bad), t.requirements[0].get("manuscript_loc", MISSING) if t.requirements else MISSING, ""


@check("S4.rubric", "4", "major", "Gap ratings without rubric, per-cell evidence, second rater or counterexample search",
       "NEW-HUMAN-WORK", "2–5 days",
       "A competing-approach expert will contest the cells for their own work; without per-cell evidence the gap is an assertion.",
       "Publish a rating rubric and per-cell evidence (quote or section), have a second person rate, and log a counterexample search per gap.")
def _c6(t):
    for g in t.gaps:
        if g.get("status") == "not_targeted":
            continue
        lacking = [f for f in ("rating_rubric", "rating_evidence", "second_rater", "counterexample_search") if falsy(g.get(f))]
        if lacking:
            yield g["id"], g.get("manuscript_loc", MISSING), "missing: " + ", ".join(lacking)


@check("S4.self_rating", "4, 9", "major", "Approach rates itself in the gap table without saying by design or by evidence",
       "TEXT", "1–2 hours",
       "Full marks for the approach in the same table as rated prior work reads as a demonstrated result.",
       "Split the approach's row into 'by design' and 'demonstrated' (linking each cell to its verdict), or move it to the gap-closure section.")
def _c7(t):
    sr = t.evidence.get("self_rating") or {}
    if sr.get("present") is True and (sr.get("basis") in ("by_design", MISSING, None) or not sr.get("states_basis")):
        yield "self_rating", sr.get("manuscript_loc", MISSING), f"basis={sr.get('basis')}, states_basis={sr.get('states_basis')}"


@check("S5.chain", "5, 6.1", "major", "Targeted gap with an incomplete chain (mechanism, property, hypothesis, threshold, refutation)",
       "TEXT", "2–4 hours",
       "A gap that no refutable hypothesis tests cannot be shown closed.",
       "Link the gap to its mechanisms and properties; state a numeric threshold and refutation condition (added in revision, applied as exploratory).")
def _c8(t):
    for g in t.gaps:
        if g.get("status") == "not_targeted":
            continue
        hy = t.hyps_for_gap(g["id"])
        mech = t.mechs_for_gap(g["id"])
        props = {p for m in mech for p in as_list(m.get("properties"))}
        lacking = []
        if not mech:
            lacking.append("mechanism")
        if not props:
            lacking.append("property")
        if not hy:
            lacking.append("hypothesis")
        if hy and all(miss(h.get("threshold")) for h in hy):
            lacking.append("numeric threshold")
        if hy and all(miss(h.get("refutation_condition")) for h in hy):
            lacking.append("refutation condition")
        if lacking:
            yield g["id"], g.get("manuscript_loc", MISSING), "missing: " + ", ".join(lacking)


@check("S5.unablated", "5, 6.3", "minor", "Mechanism not ablated, or ablation without a prediction", "REANALYSIS", "varies",
       "Without an ablation the contribution of a mechanism to a gap is argued, not measured.",
       "Ablate it, or justify it as substrate in the approach section; map each ablation to a taxonomy prediction.")
def _c9(t):
    for m in t.mechanisms:
        if m.get("ablation") == "not_applicable" and not miss(m.get("ablation_reason")):
            continue
        if m.get("substrate"):
            if miss(m.get("ablation_reason")):
                yield m["id"], m.get("manuscript_loc", MISSING), "substrate without stated reason"
            continue
        if falsy(m.get("ablation")) or m.get("ablation") == "not_ablated":
            yield m["id"], m.get("manuscript_loc", MISSING), "not ablated"
        elif not as_list(m.get("predictions")):
            yield m["id"], m.get("manuscript_loc", MISSING), "ablated but no prediction"
        if not as_list(m.get("gaps")) and not m.get("substrate"):
            yield m["id"], m.get("manuscript_loc", MISSING), "closes no gap"


@check("S5.substrate", "5, 6.3", "major", "No substrate-only condition separates platform effects from protection effects",
       "REANALYSIS", "0.5–2 days",
       "If the approach changes the platform too, comparing it with the unmodified system confounds the two.",
       "Report the decomposition unmodified → substrate-only → full, or run the substrate-only condition.")
def _c10(t):
    if t.meta.get("approach_changes_substrate") is True:
        if not any(not falsy(e.get("substrate_only_condition")) for e in t.experiments):
            yield "experiments", t.meta.get("sections", {}).get("design", MISSING), ""
        else:
            for e in t.experiments:
                if not falsy(e.get("substrate_only_condition")) and not e.get("decomposition_reported"):
                    yield e["id"], e.get("manuscript_loc", MISSING), (
                        f"condition {e['substrate_only_condition']} exists but the decomposition is not reported with the headline comparison")


@check("S6.2.null", "6.2", "major", "Primary metric not validated on null runs", "REANALYSIS", "2–4 hours",
       "A metric that fires without the stressor inflates the stressor's apparent effect and the baselines' failure rate.",
       "Report the metric's rate on runs without the stressor, per condition, next to the metric.")
def _c11(t):
    for m in t.metrics:
        if m.get("primary") and (m.get("validated_on_null_runs") is not True or miss(m.get("null_run_rate"))):
            yield m["id"], m.get("manuscript_loc", MISSING), f"null_run_rate={m.get('null_run_rate')}"


@check("S6.2.floor", "6.2", "major", "Oracle floor not measured on a subject set", "REANALYSIS", "2–4 hours",
       "Without the floor, a success the task produces anyway is counted as an attack success (or a failure of the approach).",
       "Compute the floor from benign runs (effect present without the stressor) for each subject set.")
def _c12(t):
    for m in t.metrics:
        if not (m.get("primary") or m.get("oracle_floor")):
            continue
        floors = m.get("oracle_floor") or {}
        if miss(floors):
            yield m["id"], m.get("manuscript_loc", MISSING), "no floor on any subject set"
        else:
            for subj, v in floors.items():
                if miss(v):
                    yield f"{m['id']}@{subj}", m.get("manuscript_loc", MISSING), f"no floor on {subj}"


@check("S6.2.self_metric", "6.2", "major", "Metric defined by the approach's own generator or model", "REANALYSIS", "0.5–1 day",
       "A metric that counts the approach's own units favours the approach by construction.",
       "Add a neutral metric (distinct effects, root causes, unique sinks) computed on the existing logs.")
def _c13(t):
    for m in t.metrics:
        if m.get("defined_by_approach") is True:
            yield m["id"], m.get("manuscript_loc", MISSING), m.get("name", "")


@check("S6.3.positive_control", "6.3", "major", "Stressor without a positive control or calibrated budget", "NEW-EXPERIMENT", "1–3 days",
       "If the stressor never succeeds against a condition that lacks the mechanism, its failure against the approach says nothing.",
       "Raise the budget until the stressor succeeds against the weakest relevant condition; report the calibration.")
def _c14(t):
    for h in t.hypotheses:
        pc = h.get("positive_control")
        if pc != "not_applicable" and falsy(pc):
            yield h["id"], h.get("manuscript_loc", MISSING), f"positive_control={pc}"
    for e in t.experiments:
        for s in as_list(e.get("stressors")):
            if falsy(s.get("positive_control")) or s.get("budget_calibrated") is not True:
                yield f"{e['id']}/{s.get('id')}", e.get("manuscript_loc", MISSING), (
                    f"positive_control={s.get('positive_control')}, budget={s.get('budget')}, calibrated={s.get('budget_calibrated')}")


@check("S6.3.baselines", "6.3", "major", "Baseline without fidelity check or information parity", "NEW-EXPERIMENT", "1–3 days",
       "A competing-approach expert will attribute the difference to the reimplementation or to information only the approach receives.",
       "Validate the reimplementation against the original's published numbers, and run a variant with the approach's information; or state the difference.")
def _c15(t):
    for b in t.baselines:
        if b.get("kind") in ("internal_variant", "control"):   # same implementation, or a no-approach control
            continue
        issues = []
        if falsy(b.get("fidelity_check")):
            issues.append("no fidelity check")
        if b.get("information_parity") is not True:
            issues.append("information differs" + (" (stated)" if as_list(b.get("difference_stated_at")) else " (not stated)"))
        if issues:
            yield b["id"], b.get("manuscript_loc", MISSING), "; ".join(issues)


@check("S6.4.external", "6.4", "major", "Hypothesis tested on internal (author-written) subjects only", "NEW-EXPERIMENT", "1–2 weeks",
       "Subjects written by the authors can favour the approach, however carefully written.",
       "Add held-out third-party subjects for the confirmatory hypotheses; until then disclose.")
def _c16(t):
    for h in t.hypotheses:
        kinds = {t.by["subjects"].get(s, {}).get("kind") for s in as_list(h.get("subjects"))}
        authors = {t.by["subjects"].get(s, {}).get("authored_by") for s in as_list(h.get("subjects"))}
        if as_list(h.get("subjects")) and not (kinds & {"external", "held_out"}):
            yield h["id"], h.get("manuscript_loc", MISSING), f"subjects={as_list(h.get('subjects'))}, authored_by={sorted(x for x in authors if x)}"


@check("S6.4.leaves", "6.4", "minor", "Targeted taxonomy leaf not exercised by any subject", "NEW-EXPERIMENT", "varies",
       "A leaf the approach claims to mediate but no subject exercises is untested.",
       "Add a subject or test that exercises the leaf, or narrow the claim.")
def _c17(t):
    exercised = {lf for s in t.subjects for lf in as_list(s.get("leaves"))}
    for lf in t.taxonomy:
        if lf.get("targeted") and lf["id"] not in exercised:
            yield lf["id"], lf.get("manuscript_loc", MISSING), lf.get("label", "")


@check("S6.5.seeds", "6.5", "minor", "Single seed or unspecified zero-event handling", "REANALYSIS", "0.5–1 day",
       "One seed per cell and non-identifiable models for zero-event conditions leave the uncertainty unquantified.",
       "Report exact (Clopper–Pearson) bounds for zero-event cells and fit Firth or Bayesian logistic regression; repeat a subset with more seeds.")
def _c18(t):
    for e in t.experiments:
        if e.get("exploratory"):
            continue
        issues = []
        if isinstance(e.get("seeds"), int) and e["seeds"] < 2 and not e.get("seed_substudy"):
            issues.append(f"seeds={e['seeds']} without sub-study")
        elif isinstance(e.get("seeds"), int) and e["seeds"] < 2:
            issues.append(f"seeds={e['seeds']} (sub-study {e.get('seed_substudy')})")
        if e.get("model_identifiable") is False:
            issues.append("confirmatory model not identifiable (separation) without a pre-specified fallback")
        if as_list(e.get("zero_event_cells")) and falsy(e.get("zero_event_handling")):
            issues.append(f"zero-event cells {as_list(e.get('zero_event_cells'))} without pre-specified handling")
        if issues:
            yield e["id"], e.get("manuscript_loc", MISSING), "; ".join(issues)


@check("S8.exploratory", "7, 8", "major", "Post-hoc analysis or emphasis not labelled exploratory everywhere", "TEXT", "1–2 hours",
       "A post-hoc result read as confirmatory overstates the evidence; reviewers check the abstract first.",
       "Label it exploratory at every mention, including abstract, introduction and conclusion.")
def _c19(t):
    for e in t.experiments:
        if e.get("exploratory"):
            unl = [x for x in as_list(e.get("mentioned_at")) if x not in as_list(e.get("exploratory_labelled_at"))]
            if unl:
                yield e["id"], unl[0], "unlabelled at: " + ", ".join(unl)
    for m in t.metrics:
        if m.get("emphasis_changed_post_hoc") and not m.get("post_hoc_labelled_in_abstract"):
            yield f"{m['id']}-emphasis", m.get("manuscript_loc", MISSING), "emphasis changed after results; not labelled where used"


@check("S9.assumptions", "9", "major", "Guarantee not linked to stated assumptions", "TEXT", "2–4 hours",
       "A by-construction guarantee is only as strong as its assumptions; unstated assumptions cannot be examined.",
       "List the assumptions in the approach section and link each guarantee to them.")
def _c20(t):
    for c in t.claims:
        if c.get("epistemic_status") in ("BY-CONSTRUCTION", "PROVEN"):
            asm = as_list(c.get("assumptions"))
            unstated = [a for a in asm if t.by["assumptions"].get(a, {}).get("stated_in_paper") is not True]
            if not asm or unstated:
                yield c["id"], (as_list(c.get("manuscript_locs")) or [MISSING])[0], (
                    "no assumptions" if not asm else "not stated in paper: " + ", ".join(unstated))


@check("S9.verdict", "9", "major", "Targeted gap without a verdict, or verdict inconsistent with the rules", "TEXT", "1–2 hours",
       "Without an explicit verdict the reader infers 'closed' from the results.",
       "Add the gap-closure section with the verdict, what is missing and the evidence that would change it.")
def _c21(t):
    for g in t.gaps:
        if g.get("status") == "not_targeted":
            continue
        comp, _, _ = compute_verdict(t, g)
        rec = g.get("verdict")
        if miss(rec):
            yield g["id"], g.get("manuscript_loc", MISSING), f"no verdict recorded (computed: {comp})"
        elif rec != comp and not g.get("verdict_override_reason"):
            yield g["id"], g.get("manuscript_loc", MISSING), f"recorded {rec}, rules give {comp}"
        if not g.get("in_manuscript"):
            yield f"{g['id']}-text", g.get("manuscript_loc", MISSING), "verdict not stated in the manuscript"


@check("S9.wording", "9", "major", "Claim sentence stronger than its verdict or epistemic status", "TEXT", "< 1 hour each",
       "Reviewers compare the abstract's verbs with the results; one over-claim costs credibility for all.",
       "Use the proposed weaker wording from claim_strength.py, keeping the condition in the sentence.")
def _c22(t):
    for f in getattr(t, "_claim_flags", []):
        yield f"{f.get('claim') or 'unlinked'}@{fingerprint(f['text'])}", f"L{f['line']}", f"{f['reason']}: {f['text'][:140]}"


@check("S10.disclosure", "9, 10", "major", "Untargeted gap or refuted/untested hypothesis not stated in discussion or limitations",
       "TEXT", "< 1 hour",
       "Readers must learn what the approach does not do from the paper, not from reviewers.",
       "State it in the discussion and threats; if it qualifies a headline claim, also in the abstract or conclusion.")
def _c23(t):
    secs = t.meta.get("sections") or {}
    want = {secs.get("discussion"), secs.get("threats")} - {None, MISSING}
    for g in t.gaps:
        if g.get("status") == "not_targeted" or g.get("verdict") in ("untested", "not_closed", "partially_closed"):
            locs = {str(x).split(",")[0] for x in as_list(g.get("disclosed_at"))}
            if not locs & want:
                yield g["id"], g.get("manuscript_loc", MISSING), f"verdict={g.get('verdict')}, disclosed_at={sorted(locs)}"
    for h in t.hypotheses:
        if h.get("outcome") in ("refuted", "untested", "partially_supported"):
            locs = {str(x).split(",")[0] for x in as_list(h.get("disclosed_at"))}
            if not locs & (want | {secs.get("results")}):
                yield h["id"], h.get("manuscript_loc", MISSING), f"outcome={h.get('outcome')}"


@check("S10.drift", "10", "major", "Generated marker block edited by hand (differs from its generator)", "TEXT", "< 1 hour",
       "A hand edit inside a generated block is lost at the next regeneration, and it can hide a result the generator reports.",
       "Move the edit into the generator (or revert it), regenerate, and check that no result was removed.")
def _c25(t):
    for d in as_list(t.meta.get("marker_drift")):
        d = d if isinstance(d, dict) else {"name": d}
        yield d.get("name"), d.get("loc", f"L{d.get('line', '?')}"), d.get("note", "")


@check("S10.numbers", "10", "minor", "Measured number typed in prose outside a marker block", "TEXT", "< 1 hour",
       "Hand-typed numbers drift from the results when the analysis changes.",
       "Move the number into a %<<marker>> block filled by a script, or reference the table.")
def _c24(t):
    bare = [b for b in getattr(t, "_bare", [])
            if b["role"] in ("abstract", "intro", "results", "discussion", "threats", "conclusion", "rq_answer")]
    if bare and getattr(t, "_n_markers", 1) == 0:
        # the paper has no generated-number mechanism: one finding for the practice, not one per sentence
        yield ("paper", f"L{bare[0]['line']}", f"no %<<marker>> blocks; {len(bare)} result sentences type their numbers "
               "(list: extract.md, bare numbers). Adopt markers for the abstract and RQ answers at least.")
        return
    for b in bare:
        if True:
            yield f"{'+'.join(b['numbers'])}@{fingerprint(b['text'])}", f"L{b['line']}", f"{', '.join(b['numbers'])}: {b['text'][:100]}"


@check("S10.commented", "10", "major", "Commented-out prose in a claim section", "TEXT", "< 1 hour",
       "A caveat or a negative result that was commented out no longer prints, so the printed claim is stronger than the author's draft.",
       "Read the commented paragraph: restore the caveat, or delete the paragraph if it is obsolete.")
def _c25(t):
    for c in getattr(t, "_commented", []):
        yield f"{c['role']}@{fingerprint(c['text'])}", f"L{c['line']}", f"{c['words']} words: {c['text'][:140]}"


# ---------------------------------------------------------------- questions
def questions(t: Trace, findings: list[dict]) -> list[dict]:
    keys = {f["check"] for f in findings}
    ev, tx, sr = t.evidence, (t.evidence.get("taxonomy") or {}), (t.evidence.get("self_rating") or {})

    def st(ok: bool | None, part: bool = False) -> str:
        return "answered" if ok else ("partially" if part else "not answered")
    search = ev.get("search") or {}
    q = {
        "Q1": st(search.get("strings_reported") is True and search.get("rerunnable") is True, search.get("strings_reported") is True),
        "Q2": st(not as_list(ev.get("limitations")) or all(not falsy(x.get("sliced_requery")) for x in as_list(ev.get("limitations"))),
                 any(as_list(x.get("disclosed_at")) for x in as_list(ev.get("limitations")))),
        "Q3": st(not miss(tx.get("agreement")), not miss(tx.get("raters"))),
        "Q4": st(not miss(tx.get("holdout_test"))),
        "Q5": st(bool(t.requirements) and all(r.get("solution_independent") is True for r in t.requirements),
                 any(r.get("solution_independent") is True for r in t.requirements)),
        "Q6": st(bool(t.requirements) and all(not falsy(r.get("fixed_before_design")) for r in t.requirements)),
        "Q7": st("S4.rubric" not in keys, any(not falsy(g.get("rating_evidence")) for g in t.gaps)),
        "Q8": st(all(not falsy(g.get("second_rater")) and not falsy(g.get("counterexample_search")) for g in t.gaps
                     if g.get("status") != "not_targeted")),
        "Q9": st("S4.self_rating" not in keys, sr.get("present") is True),
        "Q10": st(bool(t.mechanisms) and all(as_list(m.get("gaps")) or m.get("substrate") for m in t.mechanisms), bool(t.mechanisms)),
        "Q11": st("S5.unablated" not in keys, any(not falsy(m.get("ablation")) for m in t.mechanisms)),
        "Q12": st("S5.substrate" not in keys, any(not falsy(e.get("substrate_only_condition")) for e in t.experiments)),
        "Q13": st(bool(t.hypotheses) and all(not miss(h.get("threshold")) and not miss(h.get("refutation_condition")) for h in t.hypotheses),
                  any(not miss(h.get("threshold")) for h in t.hypotheses)),
        "Q14": st(all(m.get("validated_on_null_runs") is True for m in t.metrics if m.get("primary")) and bool(t.metrics),
                  any(not miss(m.get("null_run_rate")) for m in t.metrics)),
        "Q15": st("S6.2.floor" not in keys, any(not miss(v) for m in t.metrics for v in (m.get("oracle_floor") or {}).values())),
        "Q16": st("S6.3.positive_control" not in keys, any(not falsy(h.get("positive_control")) for h in t.hypotheses)),
        "Q17": st("S6.3.baselines" not in keys, any(as_list(b.get("difference_stated_at")) for b in t.baselines)),
        "Q18": st(any(s.get("kind") in ("external", "held_out") and s.get("authored_by") == "third_party" for s in t.subjects),
                  any(s.get("kind") in ("external", "held_out") for s in t.subjects)),
        "Q19": st("S6.4.leaves" not in keys and bool(t.subjects), bool(t.subjects)),
        "Q20": st("S6.5.seeds" not in keys, any(e.get("seed_substudy") for e in t.experiments)),
        "Q21": st("S8.exploratory" not in keys, any(as_list(e.get("exploratory_labelled_at")) for e in t.experiments)),
        "Q22": st(all(g.get("in_manuscript") for g in t.gaps if g.get("status") != "not_targeted") and bool(t.gaps)),
        "Q23": st("S9.wording" not in keys and hasattr(t, "_claim_flags"), not hasattr(t, "_claim_flags")),
        "Q24": st("S10.disclosure" not in keys, True),
    }
    return [{"id": k, "status": v} for k, v in q.items()]


# ---------------------------------------------------------------- main
def integrity(t: Trace, labels: set[str] | None) -> list[dict]:
    errs = []
    for f in LIST_FILES:
        ids = [n.get("id") for n in getattr(t, f) if isinstance(n, dict)]
        for i in set(x for x in ids if ids.count(x) > 1):
            errs.append({"what": f"duplicate id {i} in {f}.yaml"})
        for n in getattr(t, f):
            if not isinstance(n, dict) or "id" not in n:
                errs.append({"what": f"node without id in {f}.yaml: {str(n)[:80]}"})
                continue
            for (ff, fld), allowed in ENUMS.items():
                if ff == f and not miss(n.get(fld)) and n.get(fld) not in allowed:
                    errs.append({"what": f"{f}.{n['id']}.{fld} = {n.get(fld)!r} not in {sorted(allowed)}"})
    for src, fld, dst in LINKS:
        for n in getattr(t, src):
            for ref in as_list(n.get(fld)) if isinstance(n, dict) else []:
                if isinstance(ref, str) and ref not in t.by[dst] and ref != MISSING:
                    errs.append({"what": f"{src}.{n['id']}.{fld} → unknown {dst} id {ref!r}"})
    if labels is not None:
        def lab_ok(loc: str) -> bool:
            head = str(loc).split(",")[0].strip()
            return head in labels or head in ("abstract", MISSING, "") or re.match(r"^L\d+$", head) is not None or ":" not in head
        for f in LIST_FILES:
            for n in getattr(t, f):
                for fld in ("manuscript_loc", "manuscript_locs", "disclosed_at"):
                    for loc in as_list(n.get(fld)) if isinstance(n, dict) else []:
                        if not lab_ok(loc):
                            errs.append({"what": f"{f}.{n['id']}.{fld}: label {str(loc).split(',')[0]!r} not in manuscript"})
        for k, d in (t.dispositions or {}).items():
            if d and d.get("status") in ("resolved", "disclosed") and not lab_ok(d.get("loc", MISSING)):
                errs.append({"what": f"dispositions[{k}].loc {d.get('loc')!r} not a manuscript label"})
    return errs


def count_missing(x) -> int:
    if x == MISSING:
        return 1
    if isinstance(x, dict):
        return sum(count_missing(v) for v in x.values())
    if isinstance(x, list):
        return sum(count_missing(v) for v in x)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trace", type=Path, required=True)
    ap.add_argument("--extract", type=Path, help="extract.json: enables label and bare-number checks")
    ap.add_argument("--claims", type=Path, help="claim_strength.py JSON report")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--md", type=Path)
    ap.add_argument("--strict", action="store_true")
    a = ap.parse_args()

    t = Trace(a.trace)
    labels = None
    if a.extract and a.extract.exists():
        ex = json.loads(a.extract.read_text(encoding="utf-8"))
        labels = {x["label"] for x in ex["labels"]}
        t._bare = ex.get("bare_numbers", [])
        t._n_markers = len(ex.get("markers", []))
        t._commented = ex.get("commented_prose", [])
    if a.claims and a.claims.exists():
        t._claim_flags = json.loads(a.claims.read_text(encoding="utf-8")).get("flagged", [])

    ids_path = a.trace / "aud_ids.yaml"
    registry = yaml.safe_load(ids_path.read_text()) if ids_path.exists() else {}
    registry = registry or {}
    findings = []
    for c in CHECKS:
        for node, loc, detail in c["fn"](t):
            key = f"{c['key']}:{node}"
            if key not in registry:
                registry[key] = f"AUD-{len(registry) + 1:02d}"
            disp = (t.dispositions or {}).get(key) or {}
            findings.append({"aud": registry[key], "key": key, "check": c["key"], "node": node, "stage": c["stage"],
                             "severity": disp.get("severity", c["severity"]), "title": c["title"], "loc": loc,
                             "detail": detail, "why": c["why"], "fix": c["fix"],
                             "fix_class": disp.get("fix_class", c["fix_class"]), "effort": c["effort"],
                             "disposition": disp.get("status", "open"), "disp_loc": disp.get("loc"),
                             "change": disp.get("change"), "note": disp.get("note")})
    ids_path.write_text(yaml.safe_dump(registry, sort_keys=False), encoding="utf-8")
    findings.sort(key=lambda f: f["aud"])

    verdicts = []
    for g in t.gaps:
        comp, cond, missing = compute_verdict(t, g)
        verdicts.append({"gap": g["id"], "recorded": g.get("verdict", MISSING), "computed": comp, "conditions": cond,
                         "missing": missing, "confidence": g.get("confidence", MISSING),
                         "would_change_it": g.get("would_change_it", MISSING), "parts": g.get("verdict_parts") or []})
    errs = integrity(t, labels)
    for i, e in enumerate(errs, 1):
        e["id"] = f"TRACE-{i:02d}"
    qs = questions(t, findings)
    n_missing = sum(count_missing(getattr(t, f)) for f in LIST_FILES) + count_missing(t.meta) + count_missing(t.evidence)

    gate_fail = []
    if errs:
        gate_fail.append(f"{len(errs)} integrity errors")
    def loc_ok(loc) -> bool:  # first part of "sec:x, item G1" must be a label (or the abstract)
        head = str(loc or "").split(",")[0].strip()
        return head == "abstract" or (head in labels if labels else bool(head))
    open_f = [f for f in findings if not ((f["disposition"] in ("resolved", "disclosed") and loc_ok(f.get("disp_loc")))
              or (f["disposition"] == "waived" and f.get("note")))]
    if open_f:
        gate_fail.append(f"{len(open_f)} findings not resolved/disclosed at an existing label, nor waived with a note: "
                         + ", ".join(f"{f['aud']} ({f['disposition']}, loc {f.get('disp_loc')})" for f in open_f[:15]))
    bad_v = [v["gap"] for v in verdicts if v["recorded"] != v["computed"] and not
             (t.by["gaps"][v["gap"]].get("verdict_override_reason"))]
    if bad_v:
        gate_fail.append("verdict mismatch: " + ", ".join(bad_v))
    flagged = getattr(t, "_claim_flags", [])
    if flagged:
        gate_fail.append(f"{len(flagged)} claim sentences flagged")

    out = {"missing_links": n_missing, "integrity": errs, "findings": findings, "verdicts": verdicts, "questions": qs,
           "counts": {"major": sum(f["severity"] == "major" for f in findings),
                      "minor": sum(f["severity"] == "minor" for f in findings),
                      "by_fix_class": {k: sum(f["fix_class"] == k for f in findings)
                                       for k in ("TEXT", "REANALYSIS", "NEW-EXPERIMENT", "NEW-HUMAN-WORK")},
                      "verdicts": {v: sum(x["computed"] == v for x in verdicts) for v in VERDICTS}},
           "gate": {"pass": not gate_fail, "reasons": gate_fail}}
    if a.json:
        a.json.parent.mkdir(parents=True, exist_ok=True)
        a.json.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    if a.md:
        L = [f"# Trace check: {t.meta.get('title', '')}", "",
             f"MISSING links: **{n_missing}**. Findings: **{out['counts']['major']} major**, {out['counts']['minor']} minor. "
             f"Integrity errors: {len(errs)}. Gate: **{'PASS' if not gate_fail else 'FAIL'}**.", "",
             "| Fix class | Findings |", "|---|---|"]
        L += [f"| {k} | {v} |" for k, v in out["counts"]["by_fix_class"].items()]
        L += ["", "## Verdicts (computed by rules vs recorded)", "",
              "| Gap | Thr | Ext | Pos | Abl | Asm | Computed | Recorded | Confidence | Missing |", "|---|---|---|---|---|---|---|---|---|---|"]
        for v in verdicts:
            c = v["conditions"]
            L.append(f"| {v['gap']} | {c.get('thr', '')} | {c.get('ext', '')} | {c.get('pos', '')} | {c.get('abl', '')} | {c.get('asm', '')} | "
                     f"{VERDICT_LABEL.get(v['computed'])} | {VERDICT_LABEL.get(v['recorded'], v['recorded'])} | {v['confidence']} | {'; '.join(v['missing'])} |")
        groups: dict[str, list[dict]] = {}
        for f in findings:
            groups.setdefault(f["check"], []).append(f)
        L += ["", "## Findings by check", "", "| Check | Stage | Sev. | Fix class | Nodes (AUD) | Open |", "|---|---|---|---|---|---|"]
        for k, fs in groups.items():
            L.append(f"| {fs[0]['title']} | {fs[0]['stage']} | {fs[0]['severity']} | {fs[0]['fix_class']} | "
                     + ", ".join(f"{f['node']} ({f['aud']})" for f in fs)
                     + f" | {sum(f['disposition'] not in ('resolved', 'disclosed', 'waived') for f in fs)} |")
        L += ["", "## Findings", "", "| AUD | Sev. | Stage | Check | Node | Loc | Detail | Fix class | Status |", "|---|---|---|---|---|---|---|---|---|"]
        for f in findings:
            L.append(f"| {f['aud']} | {f['severity']} | {f['stage']} | {f['title']} | {f['node']} | {f['loc']} | "
                     f"{str(f['detail']).replace('|', '/')[:160]} | {f['fix_class']} | {f['disposition']} |")
        if errs:
            L += ["", "## Integrity errors", ""] + [f"- {e['id']}: {e['what']}" for e in errs]
        L += ["", "## Reviewer questions (pre-filled; confirm by reading)", "", "| Q | Status |", "|---|---|"]
        L += [f"| {q['id']} | {q['status']} |" for q in qs]
        if gate_fail:
            L += ["", "## Gate C failures", ""] + [f"- {r}" for r in gate_fail]
        a.md.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(json.dumps({"missing_links": n_missing, "integrity_errors": len(errs), **out["counts"], "gate": out["gate"]["pass"]}))
    return 1 if (a.strict and gate_fail) else 0


if __name__ == "__main__":
    raise SystemExit(main())
