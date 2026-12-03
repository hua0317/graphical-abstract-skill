#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Synthetic regression suite for the graphical-abstract pipeline.

Builds a small synthetic case (study notes + source table), then runs
extract_case -> build_ga -> check_ga end to end:

  positive  full spec passes the gate (exit 0)
  pos2      run_case one-shot driver delivers a contract-complete
            success result.json end to end
  neg1      chart value that disagrees with the source table -> error
  neg2      narrative quote not present in the material -> error
  neg3      invalid panel role -> error
  neg4      text bullet without evidence -> error
  neg5      mechanism entity quote missing -> delegated panel error

Run:  python selfcheck_ga.py     (exit 0 iff all expectations hold)
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

NOTES = ("Tumor cells secrete CXCL12, which activates CXCR4 on T cells.\n"
         "Activated CXCR4 induces PI3K signaling in the cytoplasm.\n"
         "Drug A reduced cell viability from 100% to 42% after 48 hours.\n"
         "These results suggest CXCR4 blockade as a therapeutic "
         "strategy.\n")

CSV = "group,viability\nControl,100\nDrugA,42\n"


def ev(quote, src="notes.md"):
    return {"source_file": src, "locator": "p1", "quote": quote}


def base_spec():
    return {
        "title": "CXCR4 axis in tumor immunity",
        "canvas": {"width": 1200, "height": 760,
                   "font_family": "Arial, Helvetica, sans-serif"},
        "layout": {"columns": 2},
        "narrative": {
            "problem": {"statement": "CXCL12-CXCR4 signaling in tumors",
                        "evidence": ev("Tumor cells secrete CXCL12, "
                                       "which activates CXCR4 on T "
                                       "cells.")},
            "method": {"statement": "PI3K signaling assayed downstream "
                       "of CXCR4",
                       "evidence": ev("Activated CXCR4 induces PI3K "
                                      "signaling in the cytoplasm.")},
            "result": {"statement": "Drug A lowers viability to 42%",
                       "evidence": ev("Drug A reduced cell viability "
                                      "from 100% to 42% after 48 "
                                      "hours.")},
            "conclusion": {"statement": "CXCR4 blockade is a candidate "
                           "strategy",
                           "evidence": ev("These results suggest CXCR4 "
                                          "blockade as a therapeutic "
                                          "strategy.")},
        },
        "panels": [
            {"id": "p1-mech", "kind": "mechanism", "role": "method",
             "title": "CXCL12-CXCR4-PI3K axis",
             "spec": {
                 "compartments": [
                     {"id": "extracellular", "label": "Extracellular",
                      "kind": "space"},
                     {"id": "plasma_membrane", "label": "Plasma membrane",
                      "kind": "membrane"},
                     {"id": "cytoplasm", "label": "Cytoplasm",
                      "kind": "space"}],
                 "entities": [
                     {"id": "cxcl12", "label": "CXCL12",
                      "type": "metabolite", "compartment": "extracellular",
                      "evidence": ev("Tumor cells secrete CXCL12")},
                     {"id": "cxcr4", "label": "CXCR4", "type": "receptor",
                      "compartment": "plasma_membrane",
                      "evidence": ev("activates CXCR4 on T cells")},
                     {"id": "pi3k", "label": "PI3K", "type": "protein",
                      "compartment": "cytoplasm",
                      "evidence": ev("induces PI3K signaling")}],
                 "interactions": [
                     {"id": "e1", "source": "cxcl12", "target": "cxcr4",
                      "type": "activation", "strength": "strong",
                      "evidence": ev("CXCL12, which activates CXCR4")},
                     {"id": "e2", "source": "cxcr4", "target": "pi3k",
                      "type": "activation", "strength": "strong",
                      "evidence": ev("CXCR4 induces PI3K signaling")}],
                 "encoding": {
                     "edge_width_by_strength": {"strong": 3.0,
                                                "moderate": 2.0,
                                                "weak": 1.2,
                                                "putative": 1.2},
                     "edge_dash_putative": "4,3"}}},
            {"id": "p2-chart", "kind": "chart", "role": "result",
             "title": "Viability after 48 h",
             "spec": {
                 "chart_type": "bar", "x_label": "Treatment",
                 "y_label": "Cell viability", "unit": "%",
                 "categories": ["Control", "DrugA"],
                 "series": [{"name": "Viability", "values": [100, 42],
                             "source": {"mode": "table",
                                        "source_file": "expr.csv",
                                        "category_column": "group",
                                        "value_column": "viability"}}],
                 "value_labels": True}},
            {"id": "p3-takeaway", "kind": "text", "role": "conclusion",
             "title": "Takeaway",
             "spec": {"bullets": [
                 {"text": "CXCR4 blockade is a candidate therapeutic "
                  "strategy.",
                  "evidence": ev("CXCR4 blockade as a therapeutic "
                                 "strategy")}]}},
        ],
    }


def run(cmd, cwd=None):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable] + cmd, capture_output=True,
                       timeout=600, cwd=cwd, env=env)
    r.stderr = (r.stderr or b"").decode("utf-8", "replace")
    return r


def build_case(root):
    inp = os.path.join(root, "input")
    work = os.path.join(root, "work")
    out = os.path.join(root, "output")
    os.makedirs(inp)
    with open(os.path.join(inp, "notes.md"), "w", encoding="utf-8") as f:
        f.write(NOTES)
    with open(os.path.join(inp, "expr.csv"), "w", encoding="utf-8") as f:
        f.write(CSV)
    with open(os.path.join(inp, "task.md"), "w", encoding="utf-8") as f:
        f.write("# Draw a graphical abstract from the materials.\n")
    with open(os.path.join(inp, "case.json"), "w", encoding="utf-8") as f:
        json.dump({"case_id": "synthetic-ga-01",
                   "output_contract": {"editable_source": "",
                                       "export_artifact": "",
                                       "content_map": "",
                                       "compliance_checks": "",
                                       "exceptions": ""}}, f)
    parsed = os.path.join(work, "parsed")
    r = run([os.path.join(SCRIPT_DIR, "extract_case.py"),
             "--case", os.path.join(inp, "case.json"),
             "--input", inp, "--outdir", parsed,
             "--output", out,
             "--answers", os.path.join(work, "answers.json"),
             "--spec", os.path.join(work, "ga_spec_skeleton.json")])
    assert r.returncode == 0, "extract_case failed: %s" % r.stderr
    return inp, work, out, parsed


def run_pipeline(work, parsed, spec):
    spec_path = os.path.join(work, "ga_spec.json")
    with open(spec_path, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=1)
    figdir = os.path.join(work, "figure")
    r = run([os.path.join(SCRIPT_DIR, "build_ga.py"),
             "--spec", spec_path, "--outdir", figdir])
    if r.returncode != 0:
        return 2, "build_ga failed: %s" % r.stderr
    r = run([os.path.join(SCRIPT_DIR, "check_ga.py"),
             "--spec", spec_path,
             "--svg", os.path.join(figdir, "figure.svg"),
             "--layout", os.path.join(figdir, "layout_ga.json"),
             "--parsed", parsed,
             "--outdir", os.path.join(work, "check")])
    return r.returncode, r.stderr


def expect(name, cond, detail, failures):
    tag = "ok" if cond else "FAIL"
    print("[%s] %s" % (tag, name))
    if not cond:
        failures.append("%s: %s" % (name, detail[:400]))


def main():
    failures = []
    root = tempfile.mkdtemp(prefix="ga_selfcheck_")
    try:
        inp, work, out, parsed = build_case(root)

        # positive
        rc, err = run_pipeline(work, parsed, base_spec())
        expect("positive: full spec passes", rc == 0, err, failures)

        # neg1: chart value mismatch
        spec = base_spec()
        spec["panels"][1]["spec"]["series"][0]["values"] = [100, 43]
        rc, err = run_pipeline(work, parsed, spec)
        expect("neg1: chart value mismatch detected",
               rc == 1 and "!=" in err, err, failures)

        # neg2: narrative quote not in material
        spec = base_spec()
        spec["narrative"]["result"]["evidence"]["quote"] = \
            "no such sentence anywhere"
        rc, err = run_pipeline(work, parsed, spec)
        expect("neg2: narrative quote miss detected",
               rc == 1 and "narrative" in err, err, failures)

        # neg3: invalid panel role
        spec = base_spec()
        spec["panels"][0]["role"] = "banana"
        rc, err = run_pipeline(work, parsed, spec)
        expect("neg3: invalid role detected",
               rc == 1 and "invalid role" in err, err, failures)

        # neg4: text bullet without evidence
        spec = base_spec()
        spec["panels"][2]["spec"]["bullets"][0]["evidence"] = {}
        rc, err = run_pipeline(work, parsed, spec)
        expect("neg4: bullet without evidence detected",
               rc == 1 and "source_file missing" in err, err, failures)

        # neg5: mechanism entity quote missing
        spec = base_spec()
        spec["panels"][0]["spec"]["entities"][0]["evidence"]["quote"] = \
            "secreted by nobody"
        rc, err = run_pipeline(work, parsed, spec)
        expect("neg5: panel entity quote miss detected",
               rc == 1 and "quote not found" in err, err, failures)

        # pos2: run_case one-shot driver end-to-end
        work2 = os.path.join(root, "work_rc")
        out2 = os.path.join(root, "output_rc")
        os.makedirs(work2)
        spec2_path = os.path.join(work2, "ga_spec.json")
        with open(spec2_path, "w", encoding="utf-8") as f:
            json.dump(base_spec(), f, ensure_ascii=False, indent=1)
        r = run([os.path.join(SCRIPT_DIR, "run_case.py"),
                 "--case", os.path.join(inp, "case.json"),
                 "--input", inp, "--work", work2, "--output", out2])
        doc = {}
        rp = os.path.join(out2, "result.json")
        if os.path.isfile(rp):
            with open(rp, encoding="utf-8") as f:
                doc = json.load(f)
        filled = all(doc.get(f) for f in
                     ("editable_source", "export_artifact",
                      "content_map", "compliance_checks"))
        expect("pos2: run_case one-shot contract-complete success",
               r.returncode == 0 and doc.get("status") == "success"
               and filled
               and os.path.isfile(os.path.join(out2, "figure.svg"))
               and os.path.isfile(os.path.join(out2, "figure.png")),
               "rc=%d status=%s filled=%s stderr=%s"
               % (r.returncode, doc.get("status"), filled,
                  r.stderr[-300:]), failures)
    finally:
        shutil.rmtree(root, ignore_errors=True)

    if failures:
        print("\n%d expectation(s) FAILED" % len(failures))
        for f in failures:
            print(" - %s" % f)
        return 1
    print("\nall 7 expectations hold (2 positive + 5 negative)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
