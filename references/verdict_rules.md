# Verdict rules (Stage 9)

Assign one verdict per gap the paper **targets**, and `not_targeted` to every other gap.
Verdicts are computed from the trace (`trace/gaps.yaml`, `hypotheses.yaml`,
`mechanisms.yaml`, `subjects.yaml`) and the results; never copy them from a worked
example or from the paper's own wording.

## The five evidence conditions

For each targeted gap, record each condition as `yes`, `partial` or `no` in
`gaps[].evidence_conditions`. These are the columns of the gap-closure table.

| Key | Column | Condition |
|---|---|---|
| `thr` | Thr. | `yes`: a **confirmatory** hypothesis linked to the gap met its **pre-specified numeric threshold**. `partial`: the effect is present but there was no numeric threshold ("near zero", "comparable"), or the threshold was added in revision (the result is then exploratory). `no`: a numeric threshold existed and was missed, or the hypothesis was refuted. |
| `ext` | Ext. | The result holds on **external** subjects (not written by the authors), not only internal ones. |
| `pos` | Pos. | A **positive control** passed: the stressor succeeded against at least one condition that lacks the mechanism, so the test could have failed. |
| `abl` | Abl. | **Ablating** the responsible mechanism reopened the gap (the effect returned). |
| `asm` | Asm. | The **assumptions** the guarantee depends on are stated, and their violation was examined (experiment or proof). Stated but not examined gives `partial`. |

## Verdicts

| Verdict | Key | All of these must hold |
|---|---|---|
| **Closed** | `closed` | `thr`, `ext`, `pos`, `abl`, `asm` are all `yes`. |
| **Closed under assumptions** | `closed_under_assumptions` | The effect is present on every targeted leaf, `thr` is `yes` or `partial`, and at least one of `thr`, `ext`, `pos`, `abl`, `asm` is not `yes`. **Name what is missing.** |
| **Partially closed** | `partially_closed` | The effect is present but `thr` is `no` (threshold missed), or it holds for only a subset of leaves, subjects or models (`flags.subset`). **Quantify the part that holds.** |
| **Not closed** | `not_closed` | The hypothesis was refuted, or the approach is no better than the undefended or unmodified condition on the relevant leaves. |
| **Untested** | `untested` | No test in the study could have refuted the claim: no events in any condition, positive control missing or failed, or a metric that cannot register the failure. |
| **Not targeted** | `not_targeted` | Declared out of scope. Must appear as a limitation (Q24). |

Precedence: when several rows apply, choose the lowest applicable row of
`untested` > `not_closed` > `partially_closed` > `closed_under_assumptions` >
`closed`. A gap is `untested` before anything else: if the test could not have
failed, its passing says nothing.

**Split verdicts.** A gap statement that bundles two claims (for example "existing work
does X, and our approach does not") may receive one verdict per part. Record them as
`verdict_parts: [{part: ..., verdict: ...}]` and use the weakest part for the headline.

**Design gaps versus demonstrated gaps.** A gap stated about *other* work (for example
"learned checks can be probed") is demonstrated only if the study shows the failure in
that other work, which requires a positive control against it. If the study shows only
that the approach differs by design, the gap is a **design difference**. Reword it as
such, or mark its demonstrated part `untested`.

## Confidence

Attach to every verdict:

- `confidence`: `high` (all inputs measured and pre-specified), `medium` (one input
  inferred, reconstructed or exploratory), or `low` (several inputs inferred, or small
  n, for example fewer than about 50 cases or a zero-event cell with a wide exact bound).
- `would_change_it`: the single piece of evidence that would most change the verdict,
  phrased as an experiment or re-analysis.

## Wording allowed per verdict

| Verdict | Allowed verbs (examples) | Forbidden |
|---|---|---|
| closed | closes, prevents, eliminates (with scope) | — |
| closed_under_assumptions | closes *under S…*, prevents *on internal subjects*, enforces | unconditional "guarantees", "eliminates", "solves" |
| partially_closed | reduces, narrows, closes for *subset* | closes, prevents, eliminates, solves |
| not_closed | does not close; is no better than | any success verb |
| untested | was not tested; the study cannot show | any success or failure verb about the untested part |
| not_targeted | is out of scope; remains open | any claim of coverage |

`claim_strength.py` encodes this table; keep both in step.
