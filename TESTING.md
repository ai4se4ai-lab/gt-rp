# Testing gt-rp (Gap-Traceable Research Protocol)

Tested on 2026-12-06 against the quality bar in Section 8 of the plan. Environment: Linux
aarch64, Python 3.12 (PyYAML, Jinja2), TinyTeX with `latexmk` (`latexdiff` and `ulem` were
installed with `tlmgr` during the test).

All runs are in `runs/` at the repo root (gitignored, not shipped): `runs/inert/` and `runs/morph-fl/`. Each works on a
**copy** of the manuscript. The source repositories were only read, never written.

## How the test differs from real use

- **Gates were passed without an author.** GATE A and GATE B were approved by the tester so
  that Mode C could run. The verdict texts, thresholds "added in revision" and dispositions in
  `runs/inert/gtrp/corrections_C.yaml` are the tester's, not the authors'. In real use the skill
  stops at each gate.
- **The GTRP protocol file is a placeholder.** `references/gtrp_protocol.md` and the question
  bank Q1–Q24 were reconstructed from the plan, because the canonical protocol file was not
  available. Stage numbers and question IDs may need remapping when it is supplied.
- **Mode C was limited** to TEXT and REANALYSIS items whose data exist (as the plan says).
  NX-1 to NX-4 and HW-1 to HW-3 remain specifications in `revision_plan.md`.

## 1. Modes A and B on INERT: passed

Run: `runs/inert/run_mode_a.sh` (pre-revision text: `paper/main.orig.tex`; latest rerun
outputs in `gtrp/modeA/`). Deliverables: `gtrp/audit_report.md`, `gtrp/revision_plan.md`.

- 52 MISSING links, 59 findings (45 major, 14 minor), 0 integrity errors. The five recorded
  verdicts equal the verdicts computed by the rules.
- Every finding of Section 9 of the plan (`references/worked_example_inert.md`) is reported:

| Section 9 item | Found as |
|---|---|
| G1 untested (probe part) / INERT side closed under assumptions | split verdict (`verdict_parts`), AUD-23, AUD-24 |
| G2, G3 closed under assumptions; G4 partially closed; G5 not targeted | verdict table; AUD-28 (B4 information parity), AUD-22 (self-defined metric) |
| Taxonomy: one rater, no κ | AUD-05 |
| Self-rated gap row | AUD-13 |
| ASR clause fires on benign runs; Goal emphasis post hoc | AUD-19, AUD-39 |
| Substrate confound (B0 → I1 → I2) | AUD-18 |
| Internal subjects only | AUD-29–33 |
| No zoo oracle floor | AUD-20, AUD-21 |
| One seed; non-identifiable mixed model | AUD-34–36 |
| I2S post hoc | AUD-38 |
| Corpus truncation | AUD-01–04 |

- Beyond Section 9, the audit found:
  - **AUD-62 (marker drift).** A hand edit inside the generated abstract had removed the negative TAMAS sentence.
  - **RA-5.** In a neutral unit (distinct goal-reaching cells at equal cost), benchmark-style suites reach *more* cells than generated suites, which weakens G4. It is reported plainly.
- Mode B produced a plan with 5 re-analyses, 4 new-experiment specifications, 3 human-work
  items, a section change list and a page budget.

## 2. Mode C on a copy of INERT: passed

Run: `runs/inert/run_mode_c.sh --strict`. It rebuilds `paper/main.tex` from
`main.orig.tex` on every run: apply changes → fill generated prose → render → fill marker
blocks → extract → claim scan → strict check.

| Criterion | Result |
|---|---|
| Re-analysis reproduces a published number first | yes: null-run rates 52.5 / 51.6 / 50.5 / 26.1% equal the paper's `p1_base_rate` |
| Manuscript compiles | yes: 72 pages (65 before), 0 undefined references, 0 undefined citations |
| Overfull boxes | 3 (2 pre-existing; 1 new of 1.05 pt in the verdict table) |
| `claim_strength.py --strict` | pass: 0 flagged sentences (6 unlinked absolute sentences listed for reading) |
| `check_trace.py --strict` | pass: 35 remaining findings, all disclosed (23), resolved (9) or waived with a reason (3); 24 findings no longer fire; verdicts consistent |
| Every number in a marker block | yes, except 3 design parameters, waived with reasons |
| New citations verified | none added; `verify_citations.py` tested separately (below) |
| Diff PDF | `paper/.gtrp-build/main-diff.pdf`, built with 0 TeX errors |

- Change log: `gtrp/revision/changes.md`, 19 entries: 13 edits to the `.tex` and 6 changes
  made in a copy of the paper's text generator, with OLD and NEW read from the blocks.
- New section: sec:gap-closure, with the traceability figure, verdict table, prediction
  scorecard, verdict paragraphs, decomposition, null-run table, zero-event bounds and the
  neutral coverage unit. The figure page was rendered to PNG and inspected (two layout fixes,
  below).
- **Page budget missed:** the plan estimated +2.7 pages, but the revision added 7 (floats
  placed on their own pages). With a page limit this would need cuts; the estimate in B3
  should count float pages.

**Citation check (`verify_citations.py`):** 5 keys from the INERT bibliography verified online
(Crossref/OpenAlex), and a second run used the cache offline. A fabricated entry is reported
`not_found` and a wrong year `mismatch`; both exit 1. DBLP now shows a bot challenge to
scripts. The script reports it as "unavailable" and falls back to OpenAlex; it does not try
to get around the challenge. Requests carry a generic User-Agent.

## 3. Mode A on a second paper (MORPH-FL, fault localization): passed after fixes

Run: `runs/morph-fl/` (copy of `MORPH-FL/docs/JSS/`). Deliverable: `gtrp/audit_report.md`.
This is an empirical comparison paper: no corpus, no taxonomy, no marker blocks, and a
pre-registration for a later phase.

- Result: G1 (knowledge gap) is *partially closed*, with 9 major and 6 minor findings. A
  reader found two findings no script can find:
  - **R-1.** The abstract makes the ordering claim that the authors' own pre-registration forbids until H2 holds.
  - **R-2.** "Did not change" is used without the equivalence wording.
- **Leakage check:** no INERT terms in any MORPH-FL output. This grep returns no matches in
  `runs/morph-fl/gtrp/`, and in the skill outside `worked_example_inert.md` and the two lines
  of SKILL.md that point to it:
  `grep -rniE "inert|tamas|\bzoo\b|declassif|prompt.injection|agentdojo"`. One leak was found
  and removed: "zoo" in a scope regex of `claim_strength.py`.
- The first run exposed generalisation faults, all fixed:
  - Taxonomy checks fired on a paper without a taxonomy. Now `evidence.taxonomy.applicable: false` skips them.
  - Gap kinds lacked "an unstudied question". Added `knowledge_gap`.
  - Internal variants and no-approach controls were flagged for reimplementation fidelity. Baseline `kind` added.
  - A paper without markers got one finding per sentence (34). Now one finding for the practice.
  - Reading found a caveat paragraph commented out in the conclusion. This became a new check, `S10.commented` (AUD-56 there). It does not fire on INERT.
- Mode B was not run on MORPH-FL (not required by the quality bar).

## 4. Faults found and fixed while testing (summary)

| Area | Fault | Fix |
|---|---|---|
| extract | `\paragraph` roles not inherited; a "Threats" heading inside related work misread | section stack; titles set roles only at top level |
| extract | inline marker openers missed; "10,000" split; code listings parsed as prose | `MARK_OPEN.search`; thousands parsing; listings skipped |
| build_trace | R items and `}` mis-parsed | `_definition` parser |
| check_trace | AUD keys used line numbers, so dispositions broke when lines moved | content fingerprints (first words); old keys migrated in the INERT run |
| check_trace | `--strict` did not verify that a disposition's location exists | checked against the manuscript's labels |
| check_trace | dispositions stored as a list were not read | both shapes accepted |
| claim_strength | an untested claim stated without strong words passed | flagged unless hedged; hedged sentences about it count as disclosures |
| claim_strength | by-construction claims got bad rewrites ("every tested handoff") | only the condition is added |
| render | `{%` (LaTeX brace + comment) parsed as a Jinja tag | escaped in the template |
| render | colour mapping used the paper's colours before they were defined | `\AtBeginDocument{\colorlet…}` |
| render | fixed cm column widths overflowed | fractions of `\textwidth` |
| render | split verdict label overflowed its box; verdict connectors crossed RQ boxes | "(split)" label with caption note; white node fill, light connectors |
| render | verdict table showed the pre-revision gaps | per-gap `evidence_text` |
| compile_check | `latexdiff` installed but not on PATH; diff broke tables and the `.bbl`; abstract not marked | found via `kpsewhich`; tables as whole units; flatten only multi-file papers; `--append-textcmd=abstract` |
| verify_citations | unrelated title hits reported as `mismatch`; HTML replies parsed as JSON | `not_found` below 0.5 similarity; reported as unavailable |
| reanalysis (run) | null-run definition broader than the paper's (81.6% instead of 52.5%) | reproduced the paper's definition first: the "reconcile first" rule in C2 |
| apply_changes | generated changes could not show OLD/NEW | `block:` with `--orig`, and `--log-only` after filling |
| tester | plan wording "most predictions reconstructed" contradicted the scorecard (4 of 9) | corrected in text and plan; C7 now requires checking sentences against the rendered tables |

## 5. Known limits

- `claim_strength.py` is lexical. It cannot see that a sentence breaks a pre-registered
  decision rule (MORPH-FL R-1). A5 and A2 tell the reader to check this.
- The traceability figure aligns verdicts with gap rows, so a hypothesis box can share a row
  with a different gap's verdict (INERT: RQ3/H3 sits on G5's row). Connectors make the link
  clear, but a reader may misread the row.
- `trace/aud_ids.yaml` keeps every key ever issued, including keys that no longer fire after
  claim patterns were corrected (INERT AUD-44, AUD-47). Numbers are never reused.
- Rerunning Mode A after Mode C needs `dispositions.yaml` moved aside (documented in C7).
- The INERT re-analysis needs the paper's own Python environment (`inert-mas/.venv`), since
  it imports the paper's loader.
