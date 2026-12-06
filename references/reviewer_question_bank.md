# Reviewer question bank (Q1–Q24)

> **STATUS: RECONSTRUCTED.** The protocol's Section 5 was not available when this skill
> was built. These 24 questions are reconstructed from the stage requirements in
> `gtrp_protocol.md` and the checks of `check_trace.py`. Replace them with the
> protocol's own questions when available; keep the IDs stable or update
> `scripts/check_trace.py` (`QUESTION_MAP`) to match.

Answer each question for the paper under audit as **answered**, **partially** or
**not answered**, with the manuscript location (label or line) that answers it.
`check_trace.py --questions` pre-fills the answer from the trace where it can; the
rest must be judged by reading the paper.

| ID | Stage | Question | Trace fields that answer it |
|---|---|---|---|
| Q1 | 1 | Are the search strings, sources and dates reported, and can the search be rerun? | evidence.search |
| Q2 | 1 | Was any source truncated (export caps, single-index access), and was it re-queried in slices? | evidence.limitations |
| Q3 | 2 | Who classified the corpus, and what is the inter-rater agreement? | evidence.taxonomy.raters, kappa |
| Q4 | 2 | Was the taxonomy tested for completeness on studies not used to build it? | evidence.taxonomy.holdout_test |
| Q5 | 3 | Are the requirements stated without reference to the proposed solution? | requirements[].solution_independent |
| Q6 | 3 | Were the requirements fixed before the design, and is there a record of that? | requirements[].fixed_before_design |
| Q7 | 4 | Is there a rubric for the gap ratings, and per-cell evidence for each rating? | gaps[].rating_rubric, rating_evidence |
| Q8 | 4 | Did a second person rate the gap matrix, and was a counterexample search done? | gaps[].second_rater, counterexample_search |
| Q9 | 4, 9 | Does the approach rate itself in the gap table, and is that rating by design or by evidence? | evidence.self_rating.basis |
| Q10 | 5 | Which mechanism closes which gap, and are there mechanisms that close none? | mechanisms[].gaps |
| Q11 | 5, 6.3 | Is every mechanism ablated, and does each ablation have a prediction? | mechanisms[].ablation, predictions |
| Q12 | 5, 6.3 | Can platform (substrate) effects be separated from protection effects? | experiments[].substrate_only_condition |
| Q13 | 6.1 | Does every hypothesis have a numeric threshold and a refutation condition? | hypotheses[].threshold, refutation_condition |
| Q14 | 6.2 | Was the primary metric validated on runs without a stressor? What is its false-positive rate? | metrics[].validated_on_null_runs |
| Q15 | 6.2 | Is the oracle floor (success the task produces anyway) measured on every subject set? | metrics[].oracle_floor |
| Q16 | 6.3 | Did each stressor (attacker, fault, load) succeed against at least one condition (positive control)? Was its budget calibrated? | hypotheses[].positive_control, experiments[].stressors |
| Q17 | 6.3 | Are the baselines faithful to the originals, and did they receive the same information as the approach? | baselines[].fidelity_check, information_parity |
| Q18 | 6.4 | Are there external or held-out subjects not written by the authors? | subjects[].kind, authored_by |
| Q19 | 6.4 | Is every targeted taxonomy leaf exercised by at least one subject? | subjects[].leaves, taxonomy[].targeted |
| Q20 | 6.5 | Are seeds and repetitions adequate, and how are zero-event cells analysed? | experiments[].seeds, zero_event_handling |
| Q21 | 7, 8 | Which analyses deviate from the preregistration, and are post-hoc analyses labelled exploratory everywhere? | experiments[].preregistered, exploratory_labelled_at |
| Q22 | 9 | Is there a verdict per targeted gap, by explicit rules, with what is missing? | gaps[].verdict |
| Q23 | 9, 10 | Do the abstract, introduction and conclusion claim no more than the verdicts allow? | claims[] + claim_strength.py |
| Q24 | 10 | Are untargeted gaps, refuted hypotheses and residual risks stated in the discussion and limitations? | gaps[].status, hypotheses[].outcome |

## Simulated reviewers (Step A5)

Write three short reviews, each with a one-paragraph summary and the **top three major
concerns**, each concern tied to Q IDs and AUD IDs.

1. **Methodologist.** Focus: Stages 1–4 and 7–8 (corpus, taxonomy reliability,
   requirement independence, gap-rating evidence, preregistration deviations,
   exploratory labelling).
2. **Competing-approach expert.** An author of the strongest baseline family. Focus:
   baseline fidelity, information parity, whether the gap the paper claims in their
   work is real (counterexample search), whether the comparison isolates the claimed
   mechanism.
3. **Statistician.** Focus: Stages 6.2 and 6.5 (metric validity on null runs, oracle
   floor, seeds, identifiability, zero-event bounds, multiple comparisons, whether
   thresholds existed before the results).

Each concern must cite a location and must not assume results the paper does not
report.
