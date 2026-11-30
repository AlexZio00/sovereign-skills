#!/usr/bin/env python3
"""line_refs.py — check file:line references in memory/handoff markdown against the real files.

Finds references like `scanner.py L1652-1672`, `app.py:42`, `financial_report.py (1811L` or
`scanner.py ... 파일 1705줄` / `scanner.py (1705 lines)` and reports, per reference:
  MISSING     the file is not found under any --root
  AMBIGUOUS   a bare file name matches more than one file (no check done)
  BEYOND_EOF  a cited line is past the end of the file
  COUNT_DRIFT a stated line count ("1705줄", "1811L", "1705 lines") differs from the real count
  ANCHOR_MOVED a backticked token in the same segment is not within the cited range (+-3),
              but exists elsewhere in the file (actual line shown)
  OK          nothing wrong found

Limits (read before trusting a clean run):
  - A line range inside the file with no backticked anchor cannot be judged: it is reported
    as UNANCHORED, not OK. Old refs like "L1652-1672" with no anchor are exactly this case.
  - Only the extensions in EXT are recognised. Refs written in prose ("1652번째 줄") are missed.
  - Bare names are resolved by searching the roots; .git, worktrees, node_modules, outputs and
    sandbox are skipped.
Read-only. Exit 1 if any MISSING/BEYOND_EOF/COUNT_DRIFT/ANCHOR_MOVED, 2 if a doc cannot be read, else 0.

Usage: line_refs.py FILE.md [...] --root /path/to/project [--root ~/.claude]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

EXT = r"(?:py|md|json|js|ts|yml|yaml|sh|toml)"
FILE_RE = re.compile(r"(?<![\w/\\.-])(?P<file>[\w./\\-]*[\w-]+\." + EXT + r")(?![\w])")
RANGE_RE = re.compile(r"(?:\bL|:)(?P<a>\d+)(?:\s*-\s*L?(?P<b>\d+))?")
COUNT_RE = re.compile(r"(?:파일\s*(?P<c1>\d+)\s*줄|\((?P<c2>\d+)L\b|\b(?P<c3>\d+)\s+lines\b)")
ANCHOR_RE = re.compile(r"`([^`\n]{4,80})`")
SKIP_DIRS = {".git", "worktrees", "node_modules", "outputs", "sandbox", "__pycache__"}
SEGMENT = 160


def _iter_files(root: Path, name: str):
    for p in root.rglob(name):
        if not SKIP_DIRS.intersection(p.parts):
            yield p


def resolve(ref: str, roots: list[Path]) -> tuple[str, list[Path]]:
    ref = ref.replace("\\", "/")
    if "/" in ref:
        hits = [r / ref for r in roots if (r / ref).is_file()]
        if not hits:  # partial path: match by suffix
            name = ref.rsplit("/", 1)[1]
            hits = [p for r in roots for p in _iter_files(r, name) if p.as_posix().endswith(ref)]
    else:
        hits = [p for r in roots for p in _iter_files(r, ref)]
    uniq = sorted({h.resolve() for h in hits})
    return ref, uniq


def check_text(text: str, roots: list[Path]) -> list[dict]:
    out = []
    matches = list(FILE_RE.finditer(text))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        seg = text[m.end(): min(end, m.end() + SEGMENT)]
        # colon form only directly after the name (avoids times like "(20:13)")
        rngs = [r for r in RANGE_RE.finditer(seg) if r.group(0).startswith("L") or r.start() == 0]
        cnt = COUNT_RE.search(seg)
        if not rngs and not cnt:
            continue
        line_no = text.count("\n", 0, m.start()) + 1
        rec = {"doc_line": line_no, "ref": m.group("file")}
        _, hits = resolve(m.group("file"), roots)
        if not hits:
            out.append({**rec, "status": "MISSING"})
            continue
        if len(hits) > 1:
            out.append({**rec, "status": "AMBIGUOUS", "detail": f"{len(hits)} files"})
            continue
        lines = hits[0].read_text(encoding="utf-8", errors="replace").splitlines()
        n = len(lines)
        probs = []
        if cnt:
            claimed = int(cnt.group("c1") or cnt.group("c2") or cnt.group("c3"))
            if claimed != n:
                probs.append(("COUNT_DRIFT", f"claimed {claimed}, actual {n}"))
        for j, rng in enumerate(rngs):
            a = int(rng.group("a"))
            b = int(rng.group("b") or a)
            if b > n:
                probs.append(("BEYOND_EOF", f"L{a}-{b} but file has {n} lines"))
            else:
                # anchors belong to the nearest range: text after this range, before the next one
                stop = rngs[j + 1].start() if j + 1 < len(rngs) else len(seg)
                anchors = ANCHOR_RE.findall(seg[rng.end():stop])
                if not anchors:
                    probs.append(("UNANCHORED", f"L{a}-{b} cannot be judged without a backticked anchor"))
                for tok in anchors:
                    lo, hi = max(1, a - 3), min(n, b + 3)
                    if any(tok in lines[k - 1] for k in range(lo, hi + 1)):
                        continue
                    found = [k + 1 for k, ln in enumerate(lines) if tok in ln]
                    if found:
                        probs.append(("ANCHOR_MOVED", f"`{tok}` at L{found[0]}, cited L{a}-{b}"))
        if not probs:
            out.append({**rec, "status": "OK", "detail": str(hits[0])})
        for st, d in probs:
            out.append({**rec, "status": st, "detail": d})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("docs", nargs="+")
    ap.add_argument("--root", action="append", required=True)
    a = ap.parse_args(argv)
    roots = [Path(r).expanduser() for r in a.root]
    bad = 0
    total = 0
    for d in a.docs:
        try:
            text = Path(d).expanduser().read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            sys.stderr.write(f"cannot read {d}: {e}\n")
            return 2
        for r in check_text(text, roots):
            total += 1
            if r["status"] in {"MISSING", "BEYOND_EOF", "COUNT_DRIFT", "ANCHOR_MOVED"}:
                bad += 1
            line = f"{r['status']:12} {Path(d).name}:{r['doc_line']} {r['ref']} {r.get('detail', '')}"
            sys.stdout.buffer.write((line + "\n").encode("utf-8", "backslashreplace"))
    sys.stdout.buffer.write(f"RESULT: refs={total} problems={bad}\n".encode())
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
