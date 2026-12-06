#!/usr/bin/env bash
# C8. Build the manuscript with latexmk and report what blocks a submission.
#
#   compile_check.sh MAIN.tex [--engine pdf|xelatex|lualatex] [--outdir DIR] [--diff OLD.tex] [--json OUT.json]
#
# Reports: build status, undefined references, undefined citations, multiply defined labels,
# overfull boxes (> 1pt) with line numbers, and missing files. Exit 1 if the build fails or any
# reference/citation is undefined. Overfull boxes are reported but do not fail the check.
# --diff OLD.tex  also builds a latexdiff PDF (OLD → MAIN) as <outdir>/diff.pdf, if latexdiff exists.
# The build runs in the manuscript's directory (relative figure paths keep working); auxiliary
# files go to --outdir (default: .gtrp-build next to the .tex), so the source tree stays clean.
set -uo pipefail

usage() { sed -n '2,11p' "$0"; exit 2; }
[[ $# -lt 1 ]] && usage
TEX=$(realpath "$1"); shift
ENGINE=pdf; OUTDIR=""; DIFF_OLD=""; JSON=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --engine) ENGINE="$2"; shift 2;;
    --outdir) OUTDIR="$2"; shift 2;;
    --diff) DIFF_OLD=$(realpath "$2"); shift 2;;
    --json) JSON=$(realpath -m "$2"); shift 2;;
    *) usage;;
  esac
done
DIR=$(dirname "$TEX"); BASE=$(basename "$TEX" .tex)
OUTDIR=${OUTDIR:-$DIR/.gtrp-build}
mkdir -p "$OUTDIR"; OUTDIR=$(realpath "$OUTDIR")
command -v latexmk >/dev/null || { echo "latexmk not found"; exit 2; }

cd "$DIR" || exit 2
# BIBINPUTS/BSTINPUTS so bibtex finds .bib/.bst files of the source dir when run in OUTDIR
export BIBINPUTS="$DIR:${BIBINPUTS:-}" BSTINPUTS="$DIR:$DIR/bst:${BSTINPUTS:-}" TEXINPUTS="$DIR:${TEXINPUTS:-}"
latexmk -"$ENGINE" -interaction=nonstopmode -halt-on-error -file-line-error -outdir="$OUTDIR" "$BASE.tex" \
  >"$OUTDIR/latexmk.out" 2>&1
STATUS=$?
LOG="$OUTDIR/$BASE.log"

undef_refs=$(grep -oE "Reference \`[^']+' on page [0-9]+ undefined" "$LOG" 2>/dev/null | sort -u)
undef_cites=$(grep -oE "Citation \`[^']+' on page [0-9]+ undefined" "$LOG" 2>/dev/null | sed -E "s/ on page [0-9]+//" | sort -u)
undef_cites_bib=$(grep -oE "I didn't find a database entry for \"[^\"]+\"" "$OUTDIR/$BASE.blg" 2>/dev/null | sort -u)
multi=$(grep -oE "Label \`[^']+' multiply defined" "$LOG" 2>/dev/null | sort -u)
overfull=$(grep -E "^Overfull \\\\[hv]box \(([0-9.]+)pt too" "$LOG" 2>/dev/null | awk -F'[()]' '{split($2,a,"pt"); if (a[1]+0 > 1.0) print}')
missing_files=$(grep -oE "File \`[^']+' not found" "$LOG" 2>/dev/null | sort -u)
errors=$(grep -E "^[^ ]+:[0-9]+: " "$LOG" 2>/dev/null | head -20)

n() { [[ -z "$1" ]] && echo 0 || printf '%s\n' "$1" | wc -l; }
echo "== compile_check: $TEX"
echo "build:              $([[ $STATUS -eq 0 ]] && echo ok || echo FAILED "(latexmk exit $STATUS, see $OUTDIR/latexmk.out)")"
echo "pdf:                $OUTDIR/$BASE.pdf"
echo "undefined refs:     $(n "$undef_refs")";   [[ -n "$undef_refs" ]] && printf '  %s\n' "$undef_refs"
echo "undefined cites:    $(n "$undef_cites")";  [[ -n "$undef_cites" ]] && printf '  %s\n' "$undef_cites"
[[ -n "$undef_cites_bib" ]] && printf '  bibtex: %s\n' "$undef_cites_bib"
echo "multiply defined:   $(n "$multi")";        [[ -n "$multi" ]] && printf '  %s\n' "$multi"
echo "overfull > 1pt:     $(n "$overfull")";     [[ -n "$overfull" ]] && printf "%s\n" "$overfull" | head -15 | sed "s/^/  /"
echo "missing files:      $(n "$missing_files")"; [[ -n "$missing_files" ]] && printf '  %s\n' "$missing_files"
[[ -n "$errors" ]] && { echo "errors:"; printf '  %s\n' "$errors"; }

DIFF_STATUS="not requested"
if [[ -n "$DIFF_OLD" ]]; then
  # latexdiff may be installed next to the TeX binaries without being on PATH (TinyTeX)
  LATEXDIFF=$(command -v latexdiff || true)
  if [[ -z "$LATEXDIFF" ]]; then
    for d in "$(kpsewhich -var-value SELFAUTOLOC 2>/dev/null)" "$(dirname "$(readlink "$(command -v latexmk)" 2>/dev/null || echo /x)")"; do
      [[ -n "$d" && -x "$d/latexdiff" ]] && { LATEXDIFF="$d/latexdiff"; break; }
    done
  fi
  if [[ -n "$LATEXDIFF" ]]; then
    # tables and TikZ pictures are marked as whole units (diffing inside alignments breaks them);
    # --flatten only for multi-file papers (it would also inline and diff the .bbl)
    FLAT=""; grep -qE '^[^%]*\\(input|include)\{' "$TEX" && FLAT="--flatten"
    "$LATEXDIFF" $FLAT --math-markup=0 --exclude-textcmd="section,subsection" --append-textcmd="abstract" \
      --config="PICTUREENV=(?:picture|tikzpicture|DIFnomarkup|tabular\*?|tabularx|longtable)[\w\d*@]*" \
      "$DIFF_OLD" "$TEX" > "$DIR/${BASE}-diff.tex" 2>"$OUTDIR/latexdiff.err"
    # best effort: force through recoverable errors, then judge by the PDF
    latexmk -"$ENGINE" -f -interaction=nonstopmode -outdir="$OUTDIR" "${BASE}-diff.tex" >"$OUTDIR/latexmk-diff.out" 2>&1 || true
    if [[ -s "$OUTDIR/${BASE}-diff.pdf" ]]; then
      n_err=$(grep -c '^!' "$OUTDIR/${BASE}-diff.log" 2>/dev/null || true)
      DIFF_STATUS="$OUTDIR/${BASE}-diff.pdf${n_err:+ ($n_err TeX errors forced through; check the marked pages)}"
      [[ "$n_err" == "0" ]] && DIFF_STATUS="$OUTDIR/${BASE}-diff.pdf"
    else
      DIFF_STATUS="FAILED (see $OUTDIR/latexdiff.err, latexmk-diff.out)"
    fi
  else
    DIFF_STATUS="latexdiff not installed (TeX Live: tlmgr install latexdiff)"
  fi
  echo "diff pdf:           $DIFF_STATUS"
fi

if [[ -n "$JSON" ]]; then
  python3 - "$JSON" <<EOF
import json, sys
j = {"tex": "$TEX", "build_ok": $STATUS == 0, "pdf": "$OUTDIR/$BASE.pdf",
     "undefined_refs": $(n "$undef_refs"), "undefined_cites": $(n "$undef_cites"),
     "multiply_defined": $(n "$multi"), "overfull_gt_1pt": $(n "$overfull"),
     "missing_files": $(n "$missing_files"), "diff": "$DIFF_STATUS"}
open(sys.argv[1], "w").write(json.dumps(j, indent=1))
EOF
fi

[[ $STATUS -ne 0 || -n "$undef_refs" || -n "$undef_cites" ]] && exit 1
exit 0
