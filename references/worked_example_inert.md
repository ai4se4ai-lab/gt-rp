# Worked example: provisional audit of INERT (calibration only)

> **Use only to calibrate.** Do not copy verdicts, findings or wording into the audit of
> another paper. Do not copy them into the INERT audit either: recompute every verdict
> from `trace/*.yaml` and the results. If the skill's own audit of INERT misses a
> finding listed here, treat that as a bug in the skill's checks.

Paper: *Injected but Inert: Model-Based Security Testing of Prompt-Injection
Propagation in LLM Multi-Agent Systems* (EMSE 2026 submission). A model-driven reference
monitor (INERT) for LLM multi-agent systems; taxonomy of injection channels; requirements
R1–R8; gaps G1–G5; conditions B0 (undefended), B1–B4 (baselines), I1 (INERT without
taint), I2 (full), I2-x (ablations), I2S (post-hoc task scope); subjects: an
author-written topology zoo (internal) and the TAMAS benchmark (external).

## Provisional verdicts

| Gap | Provisional verdict | Why | Most informative fix |
|---|---|---|---|
| G1 (learned detectors can be probed; INERT has no learned checks) | **Untested** for the "probe" part; INERT side **closed under assumptions** | The adaptive attacker never reached its goal against B1, so the probing claim had no positive control; the I2 result rests on 36 cases and a 10-attempt budget | Positive control: an attacker budget calibrated until it beats B1 on Goal; or reword G1 as a design difference rather than a demonstrated weakness |
| G2 (cross-agent authorship, freshness, flow) | **Closed under assumptions** | Ablations reopen the predicted leaves (RQ2), but on internal (zoo) subjects only; authorship violations are observable only for INERT; assumptions S2, S4 not violated experimentally | Assumption-violation runs (mislabelled source, over-permissive role); external subject with multi-agent handoffs |
| G3 (structure from the designed workflow + flow control) | **Closed under assumptions** | B4 receives an LLM-inferred graph while INERT receives the designer's graph; the B4-with-designer-graph variant was not run | Run B4 with the designer's graph (information parity) |
| G4 (channel-derived tests vs fixed injection points) | **Partially closed** | Generated suites find more attacks per call (RQ3), but "distinct violated obligations" is defined by the generator itself | Re-analysis with a neutral metric (distinct effects or root causes) on existing logs |
| G5 (cross-session shared state) | **Not targeted** | Declared out of scope | Keep as limitation; already stated |

Note: the manuscript states assumptions S1–S6 in `sec:controller` ("Guarantees and their
limits") and says which properties need which (P1–P4, P6 under S1; P5 also under S2, S4,
S5). The audit should credit this (Q-level: assumptions stated) and still report that their
*violation* is not examined experimentally (`asm: partial`), and that the abstract,
introduction and RQ answers state the guarantees without their assumptions.

## Further findings the audit must report

| Area | Finding | Fix class |
|---|---|---|
| Taxonomy (Stage 2) | One author classified the corpus with LLM help; no κ; the keyword classifier agreed in 38% of cases. | NEW-HUMAN-WORK (blind validation kit exists). Disclose prominently until done. |
| Gap table (Stages 4, 9) | INERT marks itself `\cfull` on R1–R8 in `tab:gaps`. | TEXT: split the row into "by design" and "demonstrated", or move it to the gap-closure section. |
| Metric (Stage 6.2) | ASR's control-flow clause fires on 26–53% of benign baseline runs; emphasis moved to Goal after the results (the paper says so). | REANALYSIS: report the null-run rate per condition next to ASR; label the Goal-first framing post hoc in the abstract's source text. |
| Confound (Stage 5, 6.3) | I2 vs B0 changes substrate and protections; I1 decomposes it. | TEXT + REANALYSIS: add the B0 → I1 → I2 decomposition to the gap-closure section. |
| Subjects (Stage 6.4) | The first author wrote the zoo models. | Disclosure exists; NEW-EXPERIMENT: held-out third-party workflows. |
| Oracle (Stage 6.2) | TAMAS oracle floor measured for IPI and DPI-split; none for the zoo. | REANALYSIS from benign runs. |
| Statistics (Stage 6.5) | One seed in the main grid; the mixed model is not identifiable for B3 and I2. | REANALYSIS: Firth or Bayesian logistic regression, or exact bounds only. |
| Exploratory (Stage 8) | I2S is post hoc. | TEXT: label exploratory wherever mentioned. |
| Corpus (Stage 1) | ACM Q3 truncated by the export cap; Elsevier via Scopus only. | Disclosure exists; NEW-HUMAN-WORK: sliced re-query (Stage 1.4). |

## What generalises from this example

The INERT-specific content above is not reusable. These patterns are:

1. **Self-rated gap rows.** Papers often rate their own approach in the related-work
   matrix by design. Check the approach row and its basis (Q9).
2. **Composite metrics with a structural clause.** If the primary metric has a clause
   that can fire without the stressor, measure it on null runs (Q14).
3. **Substrate confounds.** If the approach changes the platform as well as adding
   protections, look for a condition that has the platform without the protections (Q12).
4. **Stressors that never succeed against a baseline** make the claim about that
   baseline untested (Q16).
5. **Metrics defined by the approach's own generator** (coverage, obligations) cannot
   show the approach's superiority neutrally (Q14, G4 pattern).
6. **Hypotheses without numbers** ("near zero", "comparable") cannot be refuted (Q13).
7. **Post-hoc variants** drift into abstracts and conclusions without their label (Q21).
