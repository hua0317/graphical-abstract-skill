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
