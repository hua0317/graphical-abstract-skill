#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run_case.py — one-shot pipeline driver for the graphical-abstract skill.

Chains the full path in a single command so the calling Agent spends its
model budget on the spec (the scientific judgement), not on plumbing:

    extract_case -> build_ga -> export_figure -> check_ga
                 -> build_content_map -> build_result

It NEVER aborts silently: every stage failure is caught, the honest partial
result.json (already written by extract_case, or assembled here) is kept,
and the script still exits 0 unless the case itself is unreadable. A failed
hard gate does NOT delete artifacts; it downgrades status to partial and
records the gate errors in result.json, per the runtime contract.

Usage (evaluation paths shown; locally point --input/--work/--output at
your own directories):

  python $SK/scripts/run_case.py \
      --case /input/case.json --input /input \
      --work /app/work --output /app/output \
      --spec /app/work/ga_spec.json \
      [--formats png,pdf] [--skip-check]

--spec defaults to <work>/ga_spec.json. If the file does not exist when the
build stage starts, the skeleton written by extract_case is used as-is and
the result is marked partial with reason "spec_not_filled".
"""
import argparse
import io
import json
import os
import subprocess
import sys
import time

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))


def eprint(*a):
    print(*a, file=sys.stderr)


def stage(cmd, timeout=600):
    """Run a sibling script; return (rc, stderr_tail)."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        r = subprocess.run([sys.executable] + cmd, capture_output=True,
                           timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return 124, "stage timed out after %ds" % timeout
    except Exception as e:  # noqa: BLE001
        return 125, "stage launch failed: %s" % e
    err = (r.stderr or b"").decode("utf-8", "replace")
    out = (r.stdout or b"").decode("utf-8", "replace")
    tail = "\n".join((out + "\n" + err).strip().splitlines()[-12:])
    return r.returncode, tail


def read_json(p, default=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return default


def patch_result(outdir, **fields):
    """Merge fields into an existing result.json (top level + result)."""
    rp = os.path.join(outdir, "result.json")
    doc = read_json(rp)
    if not isinstance(doc, dict):
        return False
    res = doc.get("result")
    if not isinstance(res, dict):
        res = {}
        doc["result"] = res
    for k, v in fields.items():
        if k in ("uncertainties", "exceptions"):
            for container in (doc, res):
                cur = container.get(k)
                cur = cur if isinstance(cur, list) else []
                for item in (v if isinstance(v, list) else [v]):
                    if item not in cur:
                        cur.append(item)
                container[k] = cur
        else:
            doc[k] = v
            res[k] = v
    with open(rp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--input", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--spec")
    ap.add_argument("--formats", default="png,pdf")
    ap.add_argument("--skip-check", action="store_true",
                    help="export and deliver even without the hard gate; "
                         "status is marked partial and the omission is "
                         "recorded (only for export-chain emergencies)")
    args = ap.parse_args()

    t0 = time.time()
    work, outdir = args.work, args.output
    os.makedirs(work, exist_ok=True)
    os.makedirs(outdir, exist_ok=True)
    parsed = os.path.join(work, "parsed")
    figdir = os.path.join(work, "figure")
    checkdir = os.path.join(work, "check")
    spec_path = args.spec or os.path.join(work, "ga_spec.json")
    answers = os.path.join(work, "answers.json")
    problems = []

    # ---- 1. extract ------------------------------------------------
    rc, tail = stage([
        os.path.join(HERE, "extract_case.py"),
        "--case", args.case, "--input", args.input,
        "--outdir", parsed, "--output", outdir,
        "--answers", answers, "--spec", spec_path])
    if rc != 0:
        eprint(tail)
        patch_result(outdir, status="failed",
                     uncertainties=["extract_case failed rc=%d: %s"
                                    % (rc, tail[-400:])])
        eprint("[run_case] extract failed; honest stub kept in output")
        return 0

    # ---- 2. build --------------------------------------------------
    spec = read_json(spec_path)
    if not spec or not spec.get("panels"):
        problems.append("spec_not_filled: ga_spec.json has no panels; "
                        "skeleton delivered instead")
    else:
        rc, tail = stage([
            os.path.join(HERE, "build_ga.py"),
            "--spec", spec_path, "--outdir", figdir])
        if rc != 0 or not os.path.isfile(
                os.path.join(figdir, "figure.svg")):
            problems.append("build_ga failed rc=%d: %s" % (rc, tail[-400:]))
            eprint(tail)

    # ---- 3. export -------------------------------------------------
    svg = os.path.join(figdir, "figure.svg")
    if os.path.isfile(svg):
        rc, tail = stage([
            os.path.join(HERE, "export_figure.py"),
            "--svg", svg, "--outdir", figdir,
            "--formats", args.formats])
        if rc != 0:
            problems.append("export_figure rc=%d: %s" % (rc, tail[-300:]))
            eprint(tail)

    # ---- 4. hard gate ----------------------------------------------
    gate_errors = []
    layout = os.path.join(figdir, "layout_ga.json")
    export_rep = os.path.join(figdir, "export_report.json")
    if args.skip_check:
        problems.append("hard gate skipped by --skip-check")
    elif os.path.isfile(svg) and os.path.isfile(layout):
        rc, tail = stage([
            os.path.join(HERE, "check_ga.py"),
            "--spec", spec_path, "--svg", svg, "--layout", layout,
            "--parsed", parsed, "--export-report", export_rep,
            "--outdir", checkdir])
        if rc != 0:
            rep = read_json(os.path.join(checkdir, "check_ga.json"))
            if rep:
                gate_errors = [e.get("message", str(e))
                               for e in rep.get("errors", [])][:20]
            problems.append("hard gate failed: %s"
                            % ("; ".join(gate_errors[:5]) or tail[-300:]))
            eprint(tail)
    else:
        problems.append("hard gate not run: figure.svg or layout_ga.json "
                        "missing")

    # ---- 5. content map --------------------------------------------
    content_map = os.path.join(work, "content_map.json")
    if os.path.isfile(svg) and os.path.isfile(layout):
        rc, tail = stage([
            os.path.join(HERE, "build_content_map.py"),
            "--spec", spec_path, "--figure-dir", figdir,
            "--out", content_map,
            "--export-report", export_rep,
            "--check-report", os.path.join(checkdir, "check_ga.json"),
            "--change-records-out",
            os.path.join(figdir, "change_records.json")])
        if rc != 0:
            problems.append("build_content_map rc=%d" % rc)

    # ---- 6. assemble result ----------------------------------------
    status = "success" if not problems else "partial"
    includes = [p for p in (svg,
                            os.path.join(figdir, "figure.png"),
                            os.path.join(figdir, "figure.pdf"),
                            spec_path, content_map,
                            os.path.join(checkdir, "check_ga.json"),
                            export_rep,
                            os.path.join(figdir, "change_records.json"))
                if os.path.isfile(p)]
    ans = read_json(answers) or {"result": {}}
    rc, tail = stage([
        os.path.join(HERE, "build_result.py"),
        "--case", args.case, "--answers", answers,
        "--outdir", outdir] + sum([["--include", p] for p in includes],
                                  []))
    if rc != 0:
        eprint(tail)
        patch_result(outdir, status="failed",
                     uncertainties=["build_result failed rc=%d" % rc])
        return 0
    patch_result(outdir, status=status, exceptions=problems,
                 uncertainties=problems if problems else [])

    dt = time.time() - t0
    eprint("[run_case] status=%s problems=%d artifacts=%d elapsed=%.1fs"
           % (status, len(problems), len(includes), dt))
    for p in problems:
        eprint("[run_case]  - %s" % p[:300])
    return 0


if __name__ == "__main__":
    sys.exit(main())
