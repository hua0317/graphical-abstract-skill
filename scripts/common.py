#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shared helpers for the pathway-mechanism-figure skill scripts.

Stdlib only. All scripts read and write UTF-8 JSON so that results stay
reviewable and diff-able.
"""
import datetime
import io
import json
import os
import re
import sys

# Force UTF-8 on stdout/stderr so Chinese text survives any console codepage.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def eprint(*args):
    print(*args, file=sys.stderr)


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def read_json(path, default=None):
    try:
        with io.open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception as exc:
        eprint("[common] cannot read %s: %s" % (path, exc))
        return default


def write_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with io.open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def write_text(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def read_text(path, default=""):
    try:
        with io.open(path, "r", encoding="utf-8-sig") as f:
            return f.read()
    except Exception as exc:
        eprint("[common] cannot read %s: %s" % (path, exc))
        return default


# typography unification for quote matching: PDF extraction and agent
# transcription routinely differ on these codepoints even when the text
# content is identical; matching must not fail on typography alone
_TYPO = {
    "ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl",
    "–": "-", "—": "-", "−": "-", "‒": "-", "―": "-",
    "‘": "'", "’": "'", "‚": "'",
    "“": '"', "”": '"', "„": '"',
    " ": " ", " ": " ", " ": " ", " ": " ",
    "­": "",  # soft hyphen
    "µ": "μ",  # micro sign -> Greek mu (units)
}


def norm_ws(text):
    """Normalize typography + collapse whitespace runs (quote matching).

    Applied to BOTH the corpus and every evidence quote, so a verbatim
    match means same content, not same PDF codepoints."""
    t = text or ""
    for src, dst in _TYPO.items():
        t = t.replace(src, dst)
    return " ".join(t.split())


_CAND_RE = re.compile(r"^C\d+$")


def resolve_citations(spec, parsed_dir):
    """Expand candidate-id references into verbatim evidence dicts.

    The agent may cite an extracted candidate sentence by id anywhere an
    evidence object is expected:  "evidence": {"ref": "C3"}  or
    "evidence": "C3".  The id maps to parsed/evidence_candidates.json
    (built by extract_case from the very text the checker searches), so
    the quote is verbatim by construction and never retyped.  Returns
    the number of resolved references; unknown ids are left untouched
    (the evidence gate will flag them)."""
    cands = read_json(os.path.join(parsed_dir,
                                   "evidence_candidates.json"),
                      default=[]) or []
    by_id = {c.get("id"): c for c in cands if c.get("id")}
    n = [0]

    def make(c):
        return {"source_file": c.get("source_file"),
                "locator": c.get("locator"),
                "quote": c.get("sentence")}

    def walk(node):
        if isinstance(node, dict):
            for k, v in list(node.items()):
                if k in ("evidence", "source") and isinstance(v, str) \
                        and _CAND_RE.match(v.strip()) \
                        and v.strip() in by_id:
                    node[k] = make(by_id[v.strip()])
                    n[0] += 1
                elif k in ("evidence", "source") and isinstance(v, dict) \
                        and _CAND_RE.match(str(v.get("ref") or "")) \
                        and v["ref"] in by_id:
                    extra = {kk: vv for kk, vv in v.items()
                             if kk != "ref"}
                    node[k] = dict(make(by_id[v["ref"]]), **extra)
                    n[0] += 1
                else:
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(spec)
    return n[0]
