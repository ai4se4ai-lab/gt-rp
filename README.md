# Gap-Traceable Research Protocol (gt-rp)

This repository is an agent skill that aligns a finished research paper (LaTeX plus its
repository) with the Gap-Traceable Research Protocol. It follows the study along one chain:

```
evidence → taxonomy → requirements → gaps → mechanisms → properties
         → hypotheses → metrics → experiments → results → claims
```

It reports every missing link, gives each gap a verdict based on the evidence, and revises the
paper so that no claim is stronger than its verdict. The revision adds a gap-closure section
with a TikZ traceability figure and a verdict table, and corrects the abstract, evaluation,
discussion and threats.

The full procedure that an agent follows is in [SKILL.md](SKILL.md).

## Use it with an agent

### Claude Code: install as a skill

```bash
git clone <this repo> ~/.claude/skills/gt-rp
# or, from an existing clone:
ln -s "$(pwd)" ~/.claude/skills/gt-rp
```

Claude Code finds the skill by the `name` and `description` in the front matter of `SKILL.md`.
Then, in the repository of the new study, ask for example:

> Audit `paper/main.tex` against GTRP with the gt-rp skill. The paper repo is
> read-only; use `../gtrp-work/` as the workspace.

### Any other agent: point it at this repo

Give the agent this instruction:

> Read `<path to this repo>/SKILL.md` and follow it to audit `<path to main.tex>`. Set
> `SKILL=<path to this repo>`. Stop at every gate.

`SKILL.md` is self-contained. It points to `references/` and `templates/` when they are needed.

## What it does: four modes, each ending at a gate

| Mode | You get | Gate |
|---|---|---|
| **A: Audit** | `audit_report.md`: traceability table, gap verdicts, `AUD-xx` findings by protocol stage, claim-strength mismatches, reviewer-question coverage | **GATE A**: you confirm or correct the trace and the verdicts |
| **B: Plan** | `revision_plan.md`: each finding as TEXT, REANALYSIS, NEW-EXPERIMENT or NEW-HUMAN-WORK, with a section change list and a page budget | **GATE B**: you choose what to do |
| **C: Revise** | the revised copy of the `.tex`, change log (OLD → NEW for every edit), generated figures and tables, compile report, diff PDF | **GATE C**: you review the change log, the diff PDF and the verification report |
| **D: Respond** | answers to reviewer comments that map to AUD IDs and changes | none |

The default run is A → B → C. The agent stops at each gate and waits for you.

## Rules the agent must follow

- It never invents numbers, results or citations. A link the paper does not make stays `MISSING`.
- New numbers appear only inside `%<<marker>> … %<</marker>>` blocks that a script fills.
- No sentence claims more than its gap's verdict allows. `claim_strength.py` enforces this.
- It keeps the author's voice, notation and macros.
- Any citation it adds must pass `verify_citations.py` first.
- It never overwrites the original manuscript. The paper's repository is read-only, and
  Mode C works on a copy or a branch.
- It reports bad news plainly: an untested or refuted gap that bears on a headline claim is
  stated in the abstract or the conclusion.

## Requirements

- Python 3.10+ with `PyYAML` and `Jinja2`: `pip install pyyaml jinja2`
- A TeX distribution with `latexmk`. The diff PDF also needs `latexdiff` and `ulem`; on
  TinyTeX, install them with `tlmgr install latexdiff ulem`.
- Network access only for `verify_citations.py` (Crossref, arXiv, DBLP, OpenAlex). It sends a
  generic User-Agent and caches results in `refs/verified.csv`. If DBLP shows a bot check, the
  script reports it as unavailable and continues with OpenAlex.

## Running the scripts by hand

Every script prints `--help`. The core Mode A loop is:

```bash
SKILL=<path to this repo>; W=<workspace>; TEX=<main .tex>
python3 $SKILL/scripts/extract_tex.py  $TEX --out $W/extract.json --md $W/extract.md
python3 $SKILL/scripts/build_trace.py  init  --extract $W/extract.json --tex $TEX --trace $W/trace
#   ... the agent (or you) writes corrections.yaml after reading the paper and its repo ...
python3 $SKILL/scripts/build_trace.py  merge --trace $W/trace corrections.yaml
python3 $SKILL/scripts/claim_strength.py --extract $W/extract.json --trace $W/trace --json $W/claims.json --md $W/claims.md
python3 $SKILL/scripts/check_trace.py  --trace $W/trace --extract $W/extract.json --claims $W/claims.json --json $W/check.json --md $W/check.md
```

Mode C adds `render_figures.py`, `fill_markers.py`, `apply_changes.py`,
`verify_citations.py` and `compile_check.sh`, and ends with `check_trace.py --strict` and
`claim_strength.py --strict`. The steps are in SKILL.md, sections C1 to C8.

## Repository layout

| Path | Contents |
|---|---|
| `SKILL.md` | the procedure: modes, gates, steps, checks, hard rules |
| `scripts/` | extraction, trace building, checks, claim strength, rendering, marker filling, change application, citation checks, compile and diff |
| `templates/` | trace schema, report and plan templates, the gap-closure section, Jinja2 TikZ and table templates |
| `references/` | protocol stage map, verdict rules, epistemic statuses, writing rules, reviewer question bank, the INERT worked example (for calibration only) |
| `TESTING.md` | how the skill was tested on two papers, the faults found and fixed, and known limits |
| `runs/` | local test runs (gitignored) |

## Status and known limits

- **The protocol file is a placeholder.** `references/gtrp_protocol.md` and questions Q1–Q24
  were reconstructed from the plan. Replace them with the canonical GTRP protocol; stage
  numbers and question IDs may then need remapping in `check_trace.py`.
- `claim_strength.py` matches words only. It cannot detect a sentence that breaks a
  pre-registered decision rule, so the agent must read the pre-registration (step A2).
- Revisions add more pages than the plan's estimate, because new floats often land on their
  own pages. Allow for this when a page limit applies.
- See [TESTING.md](TESTING.md) for the full results and the other limits.
