#!/usr/bin/env python3
"""C8. Verify bibliography entries against DOI / arXiv / DBLP / OpenAlex, with a CSV cache.

  python verify_citations.py --bib refs.bib [--keys k1,k2 | --keys-from new_keys.txt | --cited extract.json]
                             [--cache refs/verified.csv] [--offline] [--recheck] [--md report.md]

For each entry: if it has a DOI, resolve it at Crossref; if it has an arXiv id (eprint or
an arxiv.org URL), query the arXiv API; otherwise search DBLP and then OpenAlex by title.
A match needs title similarity >= 0.88 (token Jaccard on normalised titles) and, when both
sides have them, the same year (±1) and the first author's surname.

Status: verified | mismatch (found, but title/year/author differ: check the entry) |
not_found | error | skipped (offline and not cached). Exit 1 if any requested key is not
verified. The cache (CSV) is keyed by bib key and a hash of the entry, so an edited entry
is re-checked.

Privacy: requests carry a generic User-Agent and no personal data. Use --offline to read
only the cache (no network).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

UA = "gt-rp/1.0 (citation verification; offline cache)"
FIELDS = ["key", "entry_hash", "status", "method", "found_id", "found_title", "found_year", "found_first_author",
          "similarity", "checked_utc", "note"]


def parse_bib(text: str) -> dict[str, dict]:
    entries = {}
    i = 0
    while True:
        m = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", re.S).search(text, i)
        if not m:
            break
        typ, key = m.group(1).lower(), m.group(2)
        depth, k = 1, m.end()
        while k < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[k], 0)
            k += 1
        body = text[m.end():k - 1]
        i = k
        if typ in ("comment", "string", "preamble"):
            continue
        fields = {}
        for fm in re.finditer(r"(\w+)\s*=\s*", body):
            name = fm.group(1).lower()
            j = fm.end()
            if j >= len(body):
                continue
            if body[j] == "{":
                d, e = 0, j
                while e < len(body):
                    d += {"{": 1, "}": -1}.get(body[e], 0)
                    if d == 0:
                        break
                    e += 1
                val = body[j + 1:e]
            elif body[j] == '"':
                e = body.find('"', j + 1)
                val = body[j + 1:e]
            else:
                val = re.match(r"[^,\n]*", body[j:]).group(0)
            fields.setdefault(name, val.strip())
        fields["_type"] = typ
        fields["_raw"] = text[m.start():k]
        entries[key] = fields
    return entries


def norm(s: str) -> str:
    s = re.sub(r"\\[a-zA-Z]+\s*", " ", s or "")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]+", " ", s.lower()).strip()


def sim(a: str, b: str) -> float:
    ta, tb = set(norm(a).split()), set(norm(b).split())
    return len(ta & tb) / max(1, len(ta | tb))


def surname(authors: str) -> str:
    first = re.split(r"\s+and\s+", authors or "", flags=re.I)[0].strip()
    if "," in first:
        return norm(first.split(",")[0]).split(" ")[-1] if norm(first.split(",")[0]) else ""
    parts = norm(first).split()
    return parts[-1] if parts else ""


def get(url: str, accept: str = "application/json") -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    with urllib.request.urlopen(req, timeout=25) as r:
        body = r.read()
    if accept == "application/json" and body.lstrip()[:1] == b"<":
        # e.g. DBLP's bot challenge page: the service is unavailable to scripts, not a failed match
        raise RuntimeError("HTML instead of JSON (bot check or outage)")
    return body


def via_doi(doi: str):
    d = json.loads(get("https://api.crossref.org/works/" + urllib.parse.quote(doi)))["message"]
    yr = (d.get("issued", {}).get("date-parts") or [[None]])[0][0]
    au = (d.get("author") or [{}])[0].get("family", "")
    return {"id": "doi:" + doi, "title": (d.get("title") or [""])[0], "year": yr, "author": au}


def via_arxiv(aid: str):
    x = get("http://export.arxiv.org/api/query?id_list=" + urllib.parse.quote(aid), "application/atom+xml").decode()
    ent = x.split("<entry>", 1)
    if len(ent) < 2:
        return None
    e = ent[1]
    t = re.search(r"<title>(.*?)</title>", e, re.S)
    y = re.search(r"<published>(\d{4})", e)
    au = re.search(r"<name>(.*?)</name>", e)
    return {"id": "arXiv:" + aid, "title": re.sub(r"\s+", " ", t.group(1)) if t else "", "year": int(y.group(1)) if y else None,
            "author": au.group(1).split()[-1] if au else ""}


def via_dblp(title: str):
    q = urllib.parse.quote(norm(title)[:200])
    d = json.loads(get(f"https://dblp.org/search/publ/api?q={q}&format=json&h=5"))
    hits = d.get("result", {}).get("hits", {}).get("hit", []) or []
    best = None
    for h in hits:
        info = h.get("info", {})
        au = info.get("authors", {}).get("author", [])
        au = au[0] if isinstance(au, list) and au else au
        name = au.get("text", "") if isinstance(au, dict) else str(au or "")
        cand = {"id": "dblp:" + info.get("key", ""), "title": info.get("title", ""),
                "year": int(info["year"]) if str(info.get("year", "")).isdigit() else None,
                "author": re.sub(r"\s\d{4}$", "", name).split()[-1] if name else ""}
        if best is None or sim(title, cand["title"]) > sim(title, best["title"]):
            best = cand
    return best


def via_openalex(title: str):
    q = urllib.parse.quote(norm(title)[:200])
    d = json.loads(get(f"https://api.openalex.org/works?search={q}&per-page=5"))
    best = None
    for w in d.get("results", []):
        au = (w.get("authorships") or [{}])[0].get("author", {}).get("display_name", "")
        cand = {"id": "openalex:" + str(w.get("id", "")).rsplit("/", 1)[-1], "title": w.get("title") or "",
                "year": w.get("publication_year"), "author": au.split()[-1] if au else ""}
        if best is None or sim(title, cand["title"]) > sim(title, best["title"]):
            best = cand
    return best


def judge(e: dict, found: dict | None, method: str) -> dict:
    if not found:
        return {"status": "not_found", "method": method}
    s = sim(e.get("title", ""), found["title"])
    if method in ("dblp", "openalex") and s < 0.5:   # a title search returned only unrelated works
        return {"status": "not_found", "method": method, "note": f"best title match {s:.2f}: {found['title'][:80]}"}
    year = int(re.sub(r"\D", "", e.get("year", "0"))[:4] or 0)
    notes = []
    if s < 0.88:
        notes.append(f"title similarity {s:.2f}")
    if year and found.get("year") and abs(int(found["year"]) - year) > 1:
        notes.append(f"year {year} vs {found['year']}")
    sn = surname(e.get("author", ""))
    if sn and found.get("author") and norm(found["author"]).split()[-1:] != [sn] and sn not in norm(found["author"]):
        notes.append(f"first author {sn} vs {norm(found['author'])}")
    return {"status": "verified" if not notes else "mismatch", "method": method, "found_id": found["id"],
            "found_title": found["title"][:200], "found_year": found.get("year") or "",
            "found_first_author": found.get("author", ""), "similarity": f"{s:.2f}", "note": "; ".join(notes)}


def verify(e: dict) -> dict:
    doi = (e.get("doi") or "").strip()
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi)
    arx = e.get("eprint") if "arxiv" in (e.get("archiveprefix", "") + e.get("eprinttype", "")).lower() else None
    m = re.search(r"arxiv\.org/(?:abs|pdf)/([0-9]{4}\.[0-9]{4,5})", e.get("url", "") + " " + e.get("journal", "") + " " + e.get("note", ""))
    m2 = re.search(r"arXiv[:\s]*([0-9]{4}\.[0-9]{4,5})", e.get("journal", "") + " " + e.get("note", "") + " " + e.get("volume", ""))
    arx = arx or (m.group(1) if m else None) or (m2.group(1) if m2 else None)
    tried: list[str] = []
    last: dict | None = None
    for method, fn, arg in (("doi", via_doi, doi), ("arxiv", via_arxiv, arx), ("dblp", via_dblp, e.get("title")),
                            ("openalex", via_openalex, e.get("title"))):
        if not arg:
            continue
        try:
            r = judge(e, fn(arg), method)
        except Exception as ex:  # network or parse error: try the next resolver
            tried.append(f"{method}: unavailable ({ex if isinstance(ex, RuntimeError) else type(ex).__name__})")
            continue
        finally:
            time.sleep(0.4)
        if r["status"] == "verified":
            return r
        tried.append(f"{method}: {r['status']} {r.get('note', '')}".strip())
        if last is None or (r["status"] == "mismatch" and last["status"] != "mismatch"):
            last = r
    if last is not None:   # prefer a mismatch (something was found) over not_found
        last["note"] = "; ".join(tried)
        return last
    return {"status": "error" if tried else "not_found", "method": "", "note": "; ".join(tried) or "no title, DOI or arXiv id"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bib", type=Path, action="append", required=True)
    ap.add_argument("--keys", default="")
    ap.add_argument("--keys-from", type=Path)
    ap.add_argument("--cited", type=Path, help="extract.json: verify only keys cited in the manuscript")
    ap.add_argument("--cache", type=Path, default=Path("refs/verified.csv"))
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--recheck", action="store_true")
    ap.add_argument("--md", type=Path)
    a = ap.parse_args()

    entries = {}
    for b in a.bib:
        entries.update(parse_bib(b.read_text(encoding="utf-8", errors="replace")))
    keys = [k for k in a.keys.split(",") if k]
    if a.keys_from:
        keys += [k.strip() for k in a.keys_from.read_text().split() if k.strip()]
    if a.cited:
        keys += json.loads(a.cited.read_text())["cite_keys"]
    keys = list(dict.fromkeys(keys)) or list(entries)

    cache = {}
    if a.cache.exists():
        with a.cache.open(newline="", encoding="utf-8") as f:
            cache = {r["key"]: r for r in csv.DictReader(f)}
    results = []
    for k in keys:
        e = entries.get(k)
        if e is None:
            results.append({"key": k, "status": "missing_from_bib", "note": "cited but not in .bib"})
            continue
        h = hashlib.sha1(e["_raw"].encode()).hexdigest()[:12]
        c = cache.get(k)
        if c and c.get("entry_hash") == h and not a.recheck and c.get("status") in ("verified", "mismatch", "not_found"):
            results.append(c)
            continue
        if a.offline:
            results.append({"key": k, "entry_hash": h, "status": "skipped", "note": "offline, not cached"})
            continue
        r = {"key": k, "entry_hash": h, **verify(e), "checked_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        cache[k] = r
        results.append(r)
        print(f"{k}: {r['status']} via {r.get('method') or '-'} {r.get('found_id', '')} {r.get('note', '')}".rstrip(), file=sys.stderr)
    a.cache.parent.mkdir(parents=True, exist_ok=True)
    with a.cache.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in sorted(cache.values(), key=lambda r: r["key"]):
            w.writerow(r)
    counts = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    if a.md:
        L = ["# Citation verification", "", " ".join(f"{k}: **{v}**" for k, v in counts.items()), "",
             "| Key | Status | Method | Found | Note |", "|---|---|---|---|---|"]
        L += [f"| {r['key']} | {r['status']} | {r.get('method', '')} | {r.get('found_id', '')} | {r.get('note', '')} |"
              for r in sorted(results, key=lambda r: (r["status"] == "verified", r["key"]))]   # problems first
        a.md.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(json.dumps({"requested": len(keys), **counts}))
    return 0 if all(r["status"] == "verified" for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
