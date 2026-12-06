# GTRP revision plan: <paper title>

- Based on: `audit_report.md` of <date> (GATE A approved on <date>, with these corrections: <…>)
- Page limit: <none | n pages>; current length: <n pages>
- Branch / copy for Mode C: `<gtrp-revision branch or copy path>`

## B1. Action per finding

One row per AUD finding. Action is one of **TEXT**, **REANALYSIS**, **NEW-EXPERIMENT**,
**DISCLOSE**. Approve, edit or drop each row (column "Decision").

| AUD | Finding (short) | Action | What exactly | Resolves in | Verdict it can change | Decision |
|---|---|---|---|---|---|---|
| AUD-01 | … | TEXT | … | sec:… | — | approve / edit / drop |

### Re-analysis items (exact script changes)

#### RA-1 <name> (resolves AUD-…)
- **Data:** <result files, already on disk>
- **Script:** `<path>` (new | change to <existing script>, function <…>)
- **Computation:** <definition, step by step>
- **Output:** `<results/…json>` keys <…>; marker blocks `%<<…>>` (new) / `%<<…>>` (changed)
- **Run:** `<command>` · **Cost:** <minutes>
- **Prose that will use it:** <section, sentence>

### New experiments (specification only; no result text is written)

#### NX-1 <name> (resolves AUD-…)
- **Question / verdict it can change:** <gap> from <verdict> to <verdict>
- **Conditions:** <…> · **Subjects:** <…> · **Runs:** <n = …> · **Seeds:** <…>
- **Metric and threshold:** <metric>, <threshold>, refutation condition: <…>
- **Positive control:** <…>
- **Cost estimate:** <GPU hours / person days>
- **Until it is run:** disclosure text at <location>

### Human work (raters, participants)

#### HW-1 <name> (resolves AUD-…)
- **Task:** <…> · **People:** <who, how many, blinding> · **Materials:** <existing kit?>
- **Output:** <κ / α, decisions file> · **Effort:** <…>

### Disclosures (fix out of reach)

| AUD | Disclosure text (draft) | Where | Headline? (abstract/conclusion) |
|---|---|---|---|

## B2. Section-level change list

In manuscript order. Each change gets a CH ID in Mode C.

| Section | Planned changes (in order) | AUD IDs |
|---|---|---|
| Abstract | … | … |
| Introduction (contributions, findings) | … | … |
| Gap table / related-work matrix | … | … |
| Approach (assumptions, claim status, mechanism → gap) | … | … |
| Study design (thresholds, controls, deviations) | … | … |
| Results (RQ answers aligned to verdicts) | … | … |
| **New: Gap-closure assessment** (fig:traceability, tab:gap-closure, tab:predictions) | … | … |
| Discussion (one paragraph per verdict below Closed) | … | … |
| Threats (organised by protocol stage) | … | … |
| Conclusion | … | … |

## B3. Page budget

| Change | Est. pages (+/−) |
|---|---|
| Gap-closure section with figure and two tables | +<…> |
| … | … |
| **Net** | <…> |

Proposed cuts if over the limit (prose only; keep every condition, assumption and safety-relevant
limitation): <…>

---
**GATE B.** Approve, edit or drop items. Mode C implements only approved TEXT and REANALYSIS
items whose data exist, plus disclosures; experiments and human work stay as specifications.
