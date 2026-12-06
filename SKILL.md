---
name: gt-rp
description: Align an existing research paper (LaTeX + repo) with the Gap-Traceable Research Protocol, audit its taxonomy-to-evaluation traceability, assign gap-closure verdicts, and revise the manuscript (new gap-closure section with TikZ diagrams; revised approach, evaluation, discussion, threats, abstract). Use when the user asks to align, audit, gap-analyse or revise a study against GTRP.
---

# Gap-Traceable Research Protocol (gt-rp)

Traces a finished study along one chain, audits it against the Gap-Traceable Research
Protocol (GTRP), assigns a verdict to every gap, and revises the paper so that no claim is
stronger than its evidence:

```
evidence → taxonomy → requirements → gaps → mechanisms → properties
         → hypotheses → metrics → experiments → results → claims
```

It carries out protocol Stages 9–11 for a paper that already exists and reports which of
Stages 1–8 were skipped or done in part (`references/gtrp_protocol.md`). It works for any
topic. The INERT example (`references/worked_example_inert.md`) is for calibration only:
never copy its terms, findings or verdicts into another paper's outputs.

## Inputs
- Manuscript: main `.tex` (single file or with `\input`), `.bib`, figures directory.
- Repository: results, analysis scripts, preregistration, raw data (**read-only**).
- Optional: reviewer comments, target venue, page limit.

## Modes (the user picks one; default A→B→C, stopping at each gate)
- **A. AUDIT** → `trace/*.yaml` + `audit_report.md` (no manuscript changes)
- **B. PLAN** → `revision_plan.md`, every change classified by cost
- **C. REVISE** → patched `.tex` on a branch or copy, new figures, regenerated marker blocks, change log
- **D. RESPOND** → response-to-reviewers letter mapping each comment to a change

## Hard rules
1. Never invent numbers, results, citations or experiments. A result that does not exist is
   a TODO with an experiment spec, never prose.
2. Never type a number into prose. Numbers go through `%<<name>> … %<</name>>` marker blocks
   filled by scripts (the paper's own filler or `scripts/fill_markers.py`).
3. Never upgrade a claim beyond its verdict (`references/verdict_rules.md`) or its epistemic
   status (`references/epistemic_status.md`).
4. Keep the author's notation, macros, colour definitions and voice. Deliver exact LaTeX
   drop-in replacements: location, OLD text, NEW text (`references/writing_rules.md`).
5. Every citation added must be verified (`scripts/verify_citations.py`) before it enters the `.bib`.
6. Report bad news plainly: refuted or untested gaps are stated in the abstract or conclusion
   if they bear on a headline claim.
7. Stop at every gate and wait for the user.
8. Treat the paper's repository as read-only. Write only to the workspace and, in Mode C,
   to the revision branch or copy.

## Setup

```bash
SKILL=<path to this repo>             # e.g. ~/.claude/skills/gt-rp (a clone or symlink)
W=<workspace>                         # default: gtrp/ next to the main .tex; outside the repo if it is read-only
TEX=<main .tex>
```
Scripts need Python 3.10+ with PyYAML and Jinja2, and a TeX distribution with `latexmk`
(plus `latexdiff` for the diff PDF). All scripts run offline except
`verify_citations.py`, which caches lookups in `refs/verified.csv`.

| Script | Step | Purpose |
|---|---|---|
| `extract_tex.py` | A1 | sections, labels, claim sentences, cites, marker blocks, floats, bare numbers, commented-out prose |
| `build_trace.py` | A2 | `init` seeds `trace/*.yaml`; `merge` applies corrections; `show` counts MISSING |
| `check_trace.py` | A3, A6, C8 | AUD findings, integrity errors, computed verdicts, Q1–Q24 pre-fill, `--strict` gate |
| `claim_strength.py` | A4, C6, C8 | sentences whose wording exceeds their verdict / epistemic status |
| `render_figures.py` | C3 | traceability figure, verdict table, prediction scorecard, preamble additions |
| `fill_markers.py` | A1, C2, C3 | write generated bodies into marker blocks; `--check` structure; `--compare` drift |
| `apply_changes.py` | C7 | apply `changes.yaml` (exact OLD → NEW, all-or-nothing) and write the change log |
| `verify_citations.py` | C8 | resolve bib entries by DOI / arXiv / DBLP / OpenAlex |
| `compile_check.sh` | C8 | latexmk build; undefined refs/cites; overfull boxes; latexdiff PDF |

## First message when invoked
1. List the inputs found (main `.tex`, `.bib`, figures, results, preregistration, analysis
   scripts, marker filler) and the ones missing. Say whether `references/gtrp_protocol.md` is
   the canonical protocol or the reconstructed placeholder.
2. Ask which mode to run (default A→B→C) and whether a page limit applies.
3. Start Mode A and stop at GATE A.

---

## Mode A: Audit

**A1. Extract.**
`python3 $SKILL/scripts/extract_tex.py $TEX --out $W/extract.json --md $W/extract.md`
Check the section roles in `extract.md`. If a role is wrong (for example a "Threats" heading
inside Related Work), rerun with `--role sec:label=role`. Roles: `intro`, `approach`, `design`,
`results`, `discussion`, `threats`, `conclusion`, `related`, `background`, `body`.
If the paper fills marker blocks with its own script, refill a **scratch copy** with it and
compare: `fill_markers.py --tex $TEX --compare <scratch>/main.tex --json $W/drift.json`.
List every drifted block in `meta.marker_drift` (`{name, line, note}`) and read its diff: a
hand edit inside a generated block may hide a result (finding `S10.drift`). Read every
paragraph listed under `commented_prose` in `extract.json`: a caveat or negative sentence that
was commented out no longer prints (finding `S10.commented`).

**A2. Build the trace.**
`python3 $SKILL/scripts/build_trace.py init --extract $W/extract.json --tex $TEX --trace $W/trace`
seeds the nodes the paper defines (requirements, gaps, hypotheses, properties) with every
other field `MISSING`. Then read the paper and the repository, and fill the trace by writing a
corrections file and merging it (`build_trace.py merge --trace $W/trace corrections.yaml`):
- the schema is `templates/trace_schema.yaml`; fill every file it lists;
- record your reading of ambiguous text with `inferred: true` and `reading:`;
- **never fill a link the paper does not make**: leave `MISSING`;
- assumptions the paper relies on but does not state go in `assumptions.yaml` with
  `stated_in_paper: false`;
- predictions that appear only after the results get `stated_before_results: false`;
- write `match:` regexes in `claims.yaml` so `claim_strength.py` finds each claim's sentences;
- check the preregistration for thresholds, primary metric and deviations, and for **decision
  rules** about wording ("no ordering claim unless H2 holds"): compare every headline sentence
  with them. Check result files for what was measured (null runs, oracle floors, seeds) without
  computing new numbers;
- a paper without a literature corpus or taxonomy is not missing stages 1–2: set
  `evidence.search.applicable: false` and `evidence.taxonomy.applicable: false`. An unstudied
  question is a gap of `kind: knowledge_gap`. Baselines that are the approach's own variants or
  no-approach controls get `kind: internal_variant` or `kind: control` (no fidelity check).

**A3. Check the trace.**
`python3 $SKILL/scripts/check_trace.py --trace $W/trace --extract $W/extract.json --claims $W/claims.json --json $W/check.json --md $W/check.md`
(run A4 first so `--claims` exists, or rerun A3 after A4). The checks, each reported as
`AUD-xx` with location and protocol stage:

| Check key | Stage | Check |
|---|---|---|
| `S1.truncation` | 1, 1.4 | truncated sources re-queried in slices |
| `S2.agreement`, `S2.holdout` | 2 | inter-rater agreement; hold-out completeness test |
| `S3.independence`, `S3.fixed` | 3 | requirements solution-independent and fixed before the design |
| `S4.rubric` | 4 | rubric, per-cell evidence, second rater, counterexample search |
| `S4.self_rating` | 4, 9 | the approach's own gap-table row marked by design or by evidence |
| `S5.chain` | 5, 6.1 | each targeted gap has mechanism, property, hypothesis, threshold, refutation |
| `S5.unablated` | 5, 6.3 | each mechanism ablated, each ablation has a prediction |
| `S5.substrate` | 5, 6.3 | substrate-only condition separates platform from protection |
| `S6.2.null`, `S6.2.floor`, `S6.2.self_metric` | 6.2 | metric validated on null runs; oracle floor; neutral metric |
| `S6.3.positive_control` | 6.3 | stressors have a positive control and calibrated budget |
| `S6.3.baselines` | 6.3 | baseline fidelity and information parity, or the difference stated |
| `S6.4.external`, `S6.4.leaves` | 6.4 | external or held-out subjects; every targeted leaf exercised |
| `S6.5.seeds` | 6.5 | seeds and repetitions; pre-specified zero-event handling |
| `S8.exploratory` | 7, 8 | post-hoc analyses and emphasis labelled exploratory everywhere |
| `S9.assumptions`, `S9.verdict`, `S9.wording` | 9 | guarantees linked to assumptions; verdicts; claim wording |
| `S10.disclosure`, `S10.numbers` | 9, 10 | untargeted gaps and refutations disclosed; numbers in marker blocks (one finding if the paper has no markers at all) |
| `S10.drift`, `S10.commented` | 10 | hand edits inside generated blocks; commented-out prose in claim sections |

Findings about sentences are keyed by the sentence's first words, not by line numbers, so
an unchanged sentence keeps its AUD number and disposition when the paper is revised.

Fix every integrity error (`TRACE-xx`) before you read the findings. A finding produced by a
wrong trace is a trace bug, not a paper finding. Severity and fix class are defaults: override
them per finding in `trace/dispositions.yaml` when the paper's context warrants it, and say why.

**A4. Claim-strength scan.**
`python3 $SKILL/scripts/claim_strength.py --extract $W/extract.json --trace $W/trace --json $W/claims.json --md $W/claims.md`
For each flagged sentence, keep or improve the proposed wording. The script is lexical, so
read every flag: dismiss false positives with a waiver (`trace/claim_waivers.yaml`, with
a reason) and link unlinked absolute sentences to a claim.

**A5. Reviewer pass.** Answer Q1–Q24 of `references/reviewer_question_bank.md` as answered /
partially / not answered with the location (`check.md` pre-fills them; confirm each by
reading). Write the three simulated reviews (methodologist, competing-approach expert,
statistician), each with its top three major concerns tied to Q and AUD IDs.

**A6. Verdicts and report.** For each targeted gap, set `evidence_conditions`, `flags`,
`verdict`, `confidence` and `would_change_it` in `gaps.yaml` by the rules of
`references/verdict_rules.md`. `check_trace.py` computes the verdict from the conditions and
reports any disagreement with the recorded one: resolve it, or record
`verdict_override_reason`. Split a bundled gap with `verdict_parts`. Write
`$W/audit_report.md` from `templates/audit_report.md`.

**GATE A.** Present the audit report (summary, verdict table, major findings, what cannot be
fixed). Stop.

---

## Mode B: Plan

**B1. Revision plan** (`templates/revision_plan.md` → `$W/revision_plan.md`). For every AUD finding
pick one action:
- **TEXT**: rewording, a stated assumption, an exploratory label, moving a limitation to the discussion.
- **REANALYSIS** of existing data: new metric on cached logs, oracle floor from benign runs,
  decomposition (unmodified vs substrate-only vs full), zero-event exact bounds,
  leave-one-family-out. Write the exact script change, its output keys and the marker blocks it fills.
- **NEW-EXPERIMENT**: a complete spec (conditions, subjects, runs, cost, metric, threshold,
  refutation condition, positive control, which verdict it can change). No result text.
  Add a visible `\todo{}` only if the user asks for one.
- **DISCLOSE**: the fix is out of reach; state it in threats and, if it touches a headline
  claim, in the abstract or conclusion.
Record each decision in `trace/dispositions.yaml` (`status: planned`).

**B2. Section-level change list.** For each section, in manuscript order, list the changes
with the AUD IDs they resolve. Always include: the new gap-closure section, abstract,
introduction contributions, approach (assumptions, claim statuses), study design
(thresholds, controls, deviations), results (RQ answers aligned to verdicts), discussion,
threats (organised by protocol stage) and conclusion.

**B3. Page budget.** Estimate the effect of each change. If a limit applies, propose cuts to
prose, not to type size, and keep every safety-relevant condition and assumption.

**GATE B.** The user approves, edits or drops items. Stop.

---

## Mode C: Revise

**C1. Branch.** Work on a new git branch `gtrp-revision`, or on a copy if the repository has
uncommitted changes or is not yours to branch. Never overwrite the original in place. Keep
`main.orig.tex` (the pre-revision text) for the diff.

**C2. Re-analysis first.** Implement approved REANALYSIS items as scripts next to the paper's
analysis scripts (or in `$W/analysis/` if the repo is read-only). Reuse the paper's own
loader and metric definitions, and **reconcile first**: the script must reproduce at least one
number the paper already reports (same n, same rate) before any new number is used. A
mismatch means your definition differs from the paper's; fix it, do not report it. Run them, write results to
JSON, and fill new marker blocks: through the paper's own filler if it has one (extend its
text generator), else `fill_markers.py --from-json`. Only then write prose that uses them.

**C3. Gap-closure section.** Insert `templates/section_gap_closure.tex`, normally between
Results and Discussion, filling its placeholders from `meta.yaml`. Then:
```bash
python3 $SKILL/scripts/render_figures.py --trace $W/trace --tex $TEX --out $W/generated
python3 $SKILL/scripts/fill_markers.py --tex $TEX --from-dir $W/generated
```
Add a `%<<gtrp_preamble>>`/`%<</gtrp_preamble>>` block to the preamble first, so the preamble
additions regenerate too (colours mapped to the paper's palette are set `\AtBeginDocument`, so
the block may come before the paper's `\definecolor`s). Rewrite the DRAFT paragraphs of `gap_closure_text` as prose in
`gaps.yaml` (`closure_text`) and re-render, so they regenerate. Write `evidence_text` per gap
for the table's last column in the revised state (the audit's `missing` text describes the
paper before revision). Set `palette` in `meta.yaml`
to the paper's `\definecolor` names. Compile, rasterise the page with the figure
(`pdftoppm -png -r 110 -f N -l N`), and inspect it for overlaps and clipped labels; adjust
`--spacing`, labels or `in_figure` and re-render until it is clean.

**C4. Approach section.** Add or tighten the assumptions list and link each guarantee to its
assumptions. Tag each guarantee with its epistemic status in the text ("by construction under
S1", "measured in RQ2"). Add a short mechanism → gap paragraph or table if the paper lacks one.
Remove mechanisms that close nothing, or justify them as substrate.

**C5. Study design and results.** State a numeric threshold and refutation condition for each
hypothesis. If the preregistration had none, say so and present the thresholds as **added in
revision**, applied to the existing results as exploratory. Add the substrate-only
decomposition, oracle floor, positive-control and null-run checks the re-analysis produced.
Rewrite each "Answer to RQ" so it states the verdict and its limits in the same words as the
gap-closure table.

**C6. Discussion, threats, abstract, introduction, conclusion.**
- Discussion: one paragraph per verdict other than *Closed*: why, and what would close it.
- Threats: organise by protocol stage (mapping, taxonomy, requirements, gap ratings, design,
  evaluation), each with mitigation and residual risk.
- Abstract, introduction, conclusion: rerun `claim_strength.py` and align every headline sentence
  with its verdict. Lead with the preregistered primary metric, or state that a different
  emphasis was chosen after the results.

**C7. Drop-in replacements.** Write `$W/revision/changes.yaml`, one entry per change (`id`,
`resolves`, `section`, `old` exact LaTeX occurring once, `new`, `why`; for text inside a
generated block: `generated: <generator: block>` and `block: <name>` instead of old/new). Then
```bash
cp main.orig.tex $TEX     # every run starts from the pre-revision text, so it is repeatable
python3 $SKILL/scripts/apply_changes.py --tex $TEX --changes $W/revision/changes.yaml --log $W/revision/changes.md --orig main.orig.tex
<the paper's filler>      # generated blocks, from the edited generator copy
python3 $SKILL/scripts/apply_changes.py … --log-only   # log OLD/NEW of generated blocks after filling
```
Put the whole sequence (apply → fill → render → fill_markers → extract → claim scan →
strict check) in one script under `$W` and rerun it after every edit. Text inside a generated
marker block is changed in its generator (for example the paper's `paper_text.py`), never in
the `.tex`. **Check every sentence you add against the rendered tables**: a plan's wording is
not evidence (for example "most predictions were reconstructed" when the scorecard shows 4 of 9).
Mark each finding `resolved` or `disclosed` in `dispositions.yaml` with the label where it
happens, and set `in_manuscript: true` for gaps whose verdict is now stated. Produce the diff
PDF (`compile_check.sh … --diff main.orig.tex`). Dispositions describe the revised manuscript:
to rerun Mode A on `main.orig.tex`, move `dispositions.yaml` aside, or its labels are reported
as unknown.

**C8. Verify.**
```bash
bash $SKILL/scripts/compile_check.sh $TEX --diff <main.orig.tex> --json $W/compile.json
python3 $SKILL/scripts/extract_tex.py $TEX --out $W/extract.json
python3 $SKILL/scripts/claim_strength.py --extract $W/extract.json --trace $W/trace --json $W/claims.json --strict
python3 $SKILL/scripts/check_trace.py --trace $W/trace --extract $W/extract.json --claims $W/claims.json --md $W/check.md --strict
python3 $SKILL/scripts/fill_markers.py --tex $TEX --check
python3 $SKILL/scripts/verify_citations.py --bib <refs.bib> --keys-from $W/revision/new_keys.txt --cache refs/verified.csv
```
The revision is done only when: the build has no undefined references or citations; every
number sits in a marker block; every added citation is verified (`verify_citations.py` exits 1 on `mismatch` or `not_found`;
a source that blocks scripts is reported as unavailable and the next one is tried); no claim
sentence is flagged;
and `check_trace.py --strict` passes (every finding resolved or disclosed at a real label, and
recorded verdicts equal computed ones).

**GATE C.** Present the change log, the diff PDF and the verification report. Stop.

---

## Mode D: Respond (optional)
**D1.** Map each reviewer comment to AUD IDs and CH IDs (a comment may map to a finding the
audit missed: add it to the trace first).
**D2.** Draft the response letter: comment, response, change with location, and, for anything
not done, the reason and the disclosure added to the paper. Never promise results that do not exist.

---

## Judgement notes
- **Design difference vs demonstrated gap.** A gap about prior work ("their checks can be
  probed") is demonstrated only with a positive control against that work. Otherwise reword
  it as a design difference or mark that part `untested` (use `verdict_parts`).
- **Self-rated rows.** An approach row with full marks in the related-work matrix is a
  by-design claim. Split it into "by design" and "demonstrated", or move it.
- **Composite metrics.** If a metric clause can fire without the stressor, measure that
  clause on null runs per condition before trusting comparisons.
- **Substrate confounds.** If the approach also changes the platform, the headline comparison
  needs the substrate-only condition beside it.
- **Generated sentences.** If the paper fills prose from scripts, edit the generator, not the
  `.tex`, or the next regeneration reverts the revision.
- **Small or zero-event cells.** Report exact bounds (for example the upper 95% bound for 0/n
  is 1 − 0.05^(1/n), about 3/n) instead of implying zero risk.
- **Confidence.** Lower it for inferred trace links, reconstructed predictions, exploratory
  thresholds and small n.

## Reference files
- `references/gtrp_protocol.md`: protocol stages (replace with the canonical protocol file)
- `references/reviewer_question_bank.md`: Q1–Q24 and the simulated reviewers
- `references/verdict_rules.md`: evidence conditions, verdicts, confidence, allowed wording
- `references/epistemic_status.md`: BY-CONSTRUCTION / PROVEN / MEASURED-CONFIRMATORY / MEASURED-EXPLORATORY / ARGUED
- `references/writing_rules.md`: voice, verdict vocabulary, numbers, figures, threats
- `references/worked_example_inert.md`: calibration example (do not copy)
- `templates/`: trace schema, report and plan templates, section skeleton, Jinja2 figure templates
