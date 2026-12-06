# Epistemic status of claims

Every entry of `trace/claims.yaml` carries one `epistemic_status`. It says **how** the
paper knows the claim, independent of whether the gap is closed. A claim can be
`BY-CONSTRUCTION` and its gap still only `closed_under_assumptions`, because the
construction rests on assumptions that were not examined.

| Status | Meaning | Evidence that must exist | How the text must say it |
|---|---|---|---|
| `BY-CONSTRUCTION` | Holds because the design makes the violating behaviour impossible (the component has no code path for it), given stated assumptions. | Design description, the assumptions (`assumptions:`), and ideally a test that the construction is implemented (unit tests, audit). | "by construction, under S1 and S2"; "the controller cannot …, provided …" |
| `PROVEN` | A theorem or mechanised proof covers it. | Proof in the paper or appendix, or a proof artefact; the model it is proven for. | "Theorem 1 shows … for model M" |
| `MEASURED-CONFIRMATORY` | Measured in a preregistered test with a pre-specified threshold. | Hypothesis with `preregistered: true` and a `threshold`; result marker. | "H2 was met: …" |
| `MEASURED-EXPLORATORY` | Measured, but not as preregistered: post-hoc variant, threshold added later, new subgroup, changed metric emphasis. | Result marker, and the label "exploratory" at every mention. | "In an exploratory analysis …"; "a post-hoc variant …" |
| `ARGUED` | Reasoned from design or literature, not measured or proven. | The argument and its premises. | "we argue"; "we expect"; "this suggests" |

## Rules

1. A claim's wording may not exceed its status: `ARGUED` claims never use "shows",
   "demonstrates" or numbers; `MEASURED-EXPLORATORY` claims never use "confirms".
2. `BY-CONSTRUCTION` claims must name their assumptions in the same sentence or the
   one before it, at least at first mention in each section.
3. A claim that mixes statuses (for example a construction plus a measured rate) is
   split into two trace claims, or takes the weaker status.
4. When the paper changed its emphasis after seeing results (for example a different
   headline metric), every claim using the new emphasis is `MEASURED-EXPLORATORY`, even
   when the underlying test was confirmatory.
5. Ordering, weakest first: `ARGUED` < `MEASURED-EXPLORATORY` <
   `MEASURED-CONFIRMATORY` < `PROVEN` ≈ `BY-CONSTRUCTION`.
   `claim_strength.py` treats `PROVEN` and `BY-CONSTRUCTION` as licensing "guarantees"
   only when the sentence also states a condition.
