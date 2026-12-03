#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""precheck.py — submission-package self-audit before `playground submit`.

The platform's server-side precheck REJECTS bundles containing unsupported
Skill resource file types (phase-1 rejections: .log/.jsonl/.jsonld/
.graphml; phase-3 rejections: .pdf inside the package). The CLI --dry-run
does NOT catch these, so run this audit locally every time before submit.

Checks (any error -> exit 1):
  1. file-type whitelist: .md .py .json .csv .txt .bib .tex only
  2. limits: <= 50 files, <= 500KB each, <= 2MB total, no symlinks
  3. SKILL.md exists with valid YAML frontmatter (name + description)
  4. GITHUB_URL.txt exists; first line looks like a GitHub URL

Usage:  python precheck.py [package_dir]   (default: parent of scripts/)
"""
import io
import os
import re
import sys

ALLOWED = {".md", ".py", ".json", ".csv", ".txt", ".bib", ".tex"}
MAX_FILES = 50
MAX_FILE_BYTES = 500 * 1024
MAX_TOTAL_BYTES = 2 * 1024 * 1024


def main(argv):
    root = (argv[1] if len(argv) > 1
            else os.path.dirname(os.path.dirname(
                os.path.abspath(__file__))))
    errors, warnings = [], []
    files = []
    for base, _dirs, names in os.walk(root):
        for n in sorted(names):
            p = os.path.join(base, n)
            rel = os.path.relpath(p, root).replace("\\", "/")
            files.append((rel, p))

    if len(files) > MAX_FILES:
        errors.append("too many files: %d > %d" % (len(files), MAX_FILES))
    total = 0
    for rel, p in files:
        if os.path.islink(p):
            errors.append("symlink not allowed: %s" % rel)
            continue
        ext = os.path.splitext(p)[1].lower()
        if ext not in ALLOWED:
            errors.append("unsupported Skill resource type: %s (%s)"
                          % (rel, ext or "(none)"))
        size = os.path.getsize(p)
        total += size
        if size > MAX_FILE_BYTES:
            errors.append("file too large: %s (%.1f KB > 500 KB)"
                          % (rel, size / 1024))
        else:
            with open(p, "rb") as f:
                raw = f.read()
            if b"\x00" in raw:
                errors.append("binary content under text extension: %s"
                              % rel)
            else:
                try:
                    raw.decode("utf-8")
                except UnicodeDecodeError:
                    errors.append("not UTF-8 text: %s" % rel)
    if total > MAX_TOTAL_BYTES:
        errors.append("package too large: %.1f KB > 2048 KB"
                      % (total / 1024))

    sk = os.path.join(root, "SKILL.md")
    if not os.path.isfile(sk):
        errors.append("SKILL.md missing at package root")
    else:
        text = io.open(sk, encoding="utf-8").read()
        m = re.match(r"^---\s*\n(.*?)\n---", text, re.S)
        if not m:
            errors.append("SKILL.md has no YAML frontmatter block")
        else:
            fm = m.group(1)
            if not re.search(r"^name:\s*\S+", fm, re.M):
                errors.append("frontmatter missing 'name'")
            if not re.search(r"^description:", fm, re.M):
                errors.append("frontmatter missing 'description'")

    gh = os.path.join(root, "GITHUB_URL.txt")
    if not os.path.isfile(gh):
        warnings.append("GITHUB_URL.txt missing (forfeits the +5 bonus)")
    else:
        first = (io.open(gh, encoding="utf-8").readline() or "").strip()
        if not re.match(r"https?://(www\.)?github\.com/\S+", first):
            warnings.append("GITHUB_URL.txt first line is not a GitHub "
                            "URL (bonus likely 0): %r" % first[:80])

    print("[precheck] root=%s files=%d total=%.1f KB"
          % (root, len(files), total / 1024))
    for w in warnings:
        print("[precheck][warn] %s" % w)
    for e in errors:
        print("[precheck][error] %s" % e)
    print("[precheck] %s" % ("PASS" if not errors else "FAIL"))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
