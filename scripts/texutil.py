"""Shared LaTeX helpers for the gt-rp scripts (stdlib only).

Line numbers are 1-based and refer to the *expanded* manuscript; each expanded line keeps
its origin (file, line) so findings can point at the real source.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

MARK_OPEN = re.compile(r"(?<!\\)%<<([A-Za-z0-9_\-:.]+)>>\s*$")   # may follow prose on the same line
MARK_CLOSE = re.compile(r"^\s*%<</([A-Za-z0-9_\-:.]+)>>\s*$")
INPUT_RE = re.compile(r"\\(?:input|include|subfile)\{([^}]+)\}")


@dataclass
class Line:
    n: int          # line number in the expanded document
    file: str       # source file (relative to the main file's directory)
    src_n: int      # line number in the source file
    text: str       # raw text, without the trailing newline


def expand(main: Path, _root: Path | None = None, _seen: set[Path] | None = None) -> list[Line]:
    """Return the manuscript as lines, with \\input/\\include expanded recursively."""
    root = _root or main.parent
    seen = _seen if _seen is not None else set()
    main = main.resolve()
    if main in seen:
        return []
    seen.add(main)
    out: list[Line] = []
    rel = str(main.relative_to(root.resolve())) if main.is_relative_to(root.resolve()) else str(main)
    for i, raw in enumerate(main.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        code = strip_comment(raw)
        m = INPUT_RE.search(code)
        if m and not code.lstrip().startswith("\\newcommand"):
            target = root / m.group(1)
            if target.suffix == "":
                target = target.with_suffix(".tex")
            if target.exists():
                out.append(Line(0, rel, i, raw))
                out.extend(expand(target, root, seen))
                continue
        out.append(Line(0, rel, i, raw))
    if _root is None:
        for k, ln in enumerate(out, 1):
            ln.n = k
    return out


def strip_comment(s: str) -> str:
    """Drop an unescaped % and everything after it."""
    i = 0
    while True:
        j = s.find("%", i)
        if j < 0:
            return s
        k, bs = j - 1, 0
        while k >= 0 and s[k] == "\\":
            bs += 1
            k -= 1
        if bs % 2 == 0:
            return s[:j]
        i = j + 1


def marker_blocks(lines: list[Line]) -> list[dict]:
    """Every %<<name>> ... %<</name>> block with its line range and body."""
    blocks, stack = [], []
    for ln in lines:
        mo, mc = MARK_OPEN.search(ln.text), MARK_CLOSE.match(ln.text)
        if mo:
            stack.append((mo.group(1), ln.n))
        elif mc and stack and stack[-1][0] == mc.group(1):
            name, start = stack.pop()
            body = "\n".join(x.text for x in lines[start:ln.n - 1])
            blocks.append({"name": name, "start": start, "end": ln.n, "body": body})
    return blocks


def marker_line_set(blocks: list[dict]) -> dict[int, str]:
    inside: dict[int, str] = {}
    for b in blocks:
        for n in range(b["start"] + 1, b["end"]):     # the marker lines themselves are comments
            inside[n] = b["name"]
    return inside


def match_brace(s: str, i: int) -> int:
    """s[i] == '{'; return the index of the matching '}' (or len(s)-1)."""
    depth = 0
    k = i
    while k < len(s):
        c = s[k]
        if c == "\\":
            k += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return k
        k += 1
    return len(s) - 1


def brace_arg(s: str, start: int) -> tuple[str, int]:
    """Return the {argument} starting at or after start, skipping one optional [..]."""
    k = start
    while k < len(s) and s[k] in " \t\n*":
        k += 1
    if k < len(s) and s[k] == "[":
        depth = 0
        while k < len(s):
            if s[k] == "[":
                depth += 1
            elif s[k] == "]":
                depth -= 1
                if depth == 0:
                    k += 1
                    break
            k += 1
    while k < len(s) and s[k] in " \t\n":
        k += 1
    if k >= len(s) or s[k] != "{":
        return "", start
    e = match_brace(s, k)
    return s[k + 1:e], e + 1


CITE_RE = re.compile(r"\\(?:cite|citep|citet|citealp|citeauthor|citeyear|parencite|textcite|autocite|footcite)\*?"
                     r"(?:\[[^\]]*\]){0,2}\{([^}]*)\}")


def cite_keys(s: str) -> list[str]:
    keys = []
    for m in CITE_RE.finditer(s):
        keys += [k.strip() for k in m.group(1).split(",") if k.strip()]
    return keys


ABBREV = r"(?:e\.g|i\.e|et al|cf|vs|Fig|Figs|Sec|Secs|Eq|Eqs|Tab|No|approx|resp|ca|etc|Ref|Refs|Def|Thm)"
_SENT_SPLIT = re.compile(r"(?<=[.!?])(?:\}|\))?\s+(?=[A-Z\\(\[])")


def split_sentences(text: str) -> list[str]:
    """Split flattened paragraph text into sentences, protecting abbreviations and decimals."""
    prot = re.sub(r"\b(" + ABBREV + r")\.", lambda m: m.group(1) + "\x00", text)
    prot = re.sub(r"(\d)\.(\d)", "\\1\x01\\2", prot)
    prot = re.sub(r"\b([A-Z])\.(?=\s?[A-Z]\.)", "\\1\x00", prot)   # initials
    parts = _SENT_SPLIT.split(prot)
    return [p.replace("\x00", ".").replace("\x01", ".").strip() for p in parts if p.strip()]


def plain(s: str) -> str:
    """Rough LaTeX → text for matching and wording checks (keeps command arguments)."""
    s = re.sub(r"\\(?:cite\w*|ref|eqref|autoref|cref|Cref|label)\*?(?:\[[^\]]*\])?\{[^}]*\}", "", s)
    s = re.sub(r"\\(?:textbf|emph|textit|texttt|textsc|mathrm|text|underline)\{", "{", s)
    s = s.replace("\\%", "%").replace("~", " ").replace("{,}", ",").replace("\\,", " ")
    s = re.sub(r"\\[a-zA-Z]+\*?", " ", s)
    s = re.sub(r"[{}$]", "", s)
    return re.sub(r"\s+", " ", s).strip()


NUM_RE = re.compile(r"(?<![A-Za-z\\\d])(\d{1,3}(?:(?:\{,\}|,)\d{3})+(?![\d])|\d+(?:\.\d+)?)(\s*\\%|\s*%)?")
STRUCTURAL_NUM = re.compile(r"^(?:[0-9]|1[0-9]|20)$")   # small integers are usually design counts


def measured_numbers(s: str) -> list[str]:
    """Numbers that look measured (decimals, percentages, or > 20), ignoring IDs like R5, G2, 70B."""
    out = []
    code = re.sub(r"\\(?:ref|label|cite\w*|eqref|autoref|cref)\*?\{[^}]*\}", "", s)
    code = re.sub(r"\\[A-Za-z]+", "", code)                       # macros (\NCorpus) are fine
    code = re.sub(r"\b[A-Za-z]+\d+[A-Za-z0-9]*\b", "", code)       # IDs: R5, G2, H1, P6, llama3
    code = re.sub(r"\b(?:19|20)\d\d[a-z]?\b", "", code)            # years
    code = re.sub(r"\[[^\]]*\]", lambda m: m.group(0) if "," in m.group(0) else "", code)
    for m in NUM_RE.finditer(code):
        tok, pct = m.group(1), m.group(2)
        if pct or "." in tok or not STRUCTURAL_NUM.match(tok.replace("{,}", "").replace(",", "")):
            out.append(tok + ("%" if pct else ""))
    return out
