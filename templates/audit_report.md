# GTRP audit: <paper title>

- Manuscript: `<path to main.tex>` (commit or date: <…>)
- Repository: `<path>` (read-only)
- Trace: `<workspace>/trace/` · Check output: `<workspace>/check.md` · Claim scan: `<workspace>/claims.md`
- Protocol: `references/gtrp_protocol.md` (<canonical | reconstructed placeholder>)
- Date: <YYYY-MM-DD>

> Verdicts are **provisional**: computed from the trace by `references/verdict_rules.md`
> and not yet approved by the authors. Nothing in this report is a new result; every number
> is quoted from a marker block or result file, with its source.

## 1. Summary

<One paragraph: what the paper claims, how much of its chain is traceable, the most
consequential findings, and what the headline claims can and cannot support.>

| Measure | Count |
|---|---|
| `MISSING` links in the trace | <n> |
| AUD findings: major / minor | <n> / <n> |
| by fix class: TEXT / REANALYSIS / NEW-EXPERIMENT / NEW-HUMAN-WORK | <n> / <n> / <n> / <n> |
| Verdicts: closed / closed under assumptions / partially / not closed / untested / not targeted | <n> / <n> / <n> / <n> / <n> / <n> |
| Claim sentences flagged by `claim_strength.py` | <n> of <n> |
| Protocol stages: done / partly / skipped | <list stage numbers> |

## 2. Traceability (one row per gap)

| Gap | Requirements | Mechanisms | Claims | Hypotheses | Metrics | Experiments | Provisional verdict (confidence) |
|---|---|---|---|---|---|---|---|
| G1 | <R…> | <M…> | <C…> | <H…> | <…> | <E…> | <verdict> (<high/medium/low>) |

For each gap, one line each: **what holds** (with the marker or table that shows it), **what is
missing** for *Closed*, and **what would change the verdict**.

## 3. Findings

Sorted by severity, then stage. IDs are stable (`trace/aud_ids.yaml`).

### AUD-xx <title> (major | minor)
- **Location:** <label / line>
- **Protocol stage:** <n>
- **Finding:** <what the trace shows, with the specific values>
- **Why a reviewer would raise it:** <one or two sentences>
- **Fix:** <concrete change>
- **Fix class:** TEXT | REANALYSIS | NEW-EXPERIMENT | NEW-HUMAN-WORK · **Effort:** <estimate>

## 4. Claim-strength mismatches

| Line | Where | Sentence (short) | Linked claim / gap | Words over licence | Proposed wording |
|---|---|---|---|---|---|

Sentences inside a generated marker block are changed in the generator script, not in the `.tex`.

## 5. Reviewer question coverage

| Q | Question (short) | Status | Location / comment |
|---|---|---|---|
| Q1 | … | answered / partially / not answered | … |

### Simulated reviewers

**Methodologist.** <summary> Major concerns: (1) … [Q…, AUD-…] (2) … (3) …

**Competing-approach expert.** <summary> Major concerns: (1) … (2) … (3) …

**Statistician.** <summary> Major concerns: (1) … (2) … (3) …

## 6. What cannot be fixed before submission, and how to disclose it

| Item | Why not now | Disclosure (where and how) | Does it touch a headline claim? |
|---|---|---|---|

---
**GATE A.** Review the trace readings marked `inferred: true`, the verdicts and the fix classes.
Reply with corrections, or approve to continue to Mode B (plan).
