#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage 5a - build content_map.json for a graphical abstract.

Maps every key figure element to its source: narrative statements,
mechanism entities/interactions (per panel), chart series values and
text bullets, each with source_file / locator / verbatim quote. Also
embeds export and compliance-check summaries and writes the provenance
record (generate mode: deterministic from spec; edit mode: reference to
edit_svg change_records.json).

Usage:
  python build_content_map.py --spec /app/work/ga_spec.json \
      --figure-dir /app/work/figure --out /app/work/content_map.json \
      [--export-report /app/work/figure/export_report.json] \
      [--check-report /app/work/check/check_ga.json] \
      [--edit-records /app/work/figure/change_records.json] \
      [--change-records-out /app/work/figure/change_records.json]
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import eprint, now_iso, read_json, write_json

ROLES = ("problem", "method", "result", "conclusion")


def ev_fields(ev):
    ev = ev or {}
    return {"source_file": ev.get("source_file"),
            "locator": ev.get("locator"),
            "quote": (ev.get("quote") or "")[:200]}


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--figure-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--export-report", default=None)
    ap.add_argument("--check-report", default=None)
    ap.add_argument("--edit-records", default=None)
    ap.add_argument("--change-records-out", default=None)
    args = ap.parse_args(argv)

    spec = read_json(args.spec, default=None)
    if spec is None:
        eprint("[cmap] cannot read spec")
        return 2
    elements = []
    # narrative statements
    for role in ROLES:
        entry = (spec.get("narrative") or {}).get(role)
        if not entry or entry.get("status") == "not_in_material":
            continue
        rec = {"figure_id": "narrative:%s" % role, "kind": "narrative",
               "role": role,
               "statement": (entry.get("statement") or "")[:200],
               "evidence_status": entry.get("evidence_status", "material")}
        rec.update(ev_fields(entry.get("evidence")))
        elements.append(rec)
    # panels
    for p in spec.get("panels") or []:
        pid, kind, role = p.get("id"), p.get("kind"), p.get("role")
        pspec = p.get("spec") or {}
        if kind in ("mechanism", "flow"):
            for e in pspec.get("entities") or []:
                rec = {"figure_id": "panel:%s/node:%s" % (pid, e.get("id")),
                       "kind": "entity", "panel": pid, "role": role,
                       "label": e.get("label"), "type": e.get("type"),
                       "compartment": e.get("compartment"),
                       "data": e.get("data"),
                       "evidence_status": e.get("evidence_status",
                                                "material")}
                rec.update(ev_fields(e.get("evidence")))
                elements.append(rec)
            for it in pspec.get("interactions") or []:
                rec = {"figure_id": "panel:%s/edge:%s" % (pid, it.get("id")),
                       "kind": "interaction", "panel": pid, "role": role,
                       "type": it.get("type"), "source": it.get("source"),
                       "target": it.get("target"),
                       "label": it.get("label"),
                       "strength": it.get("strength"),
                       "feedback": bool(it.get("feedback")),
                       "evidence_status": it.get("evidence_status",
                                                 "material")}
                rec.update(ev_fields(it.get("evidence")))
                elements.append(rec)
        elif kind == "chart":
            for s in pspec.get("series") or []:
                src = s.get("source") or {}
                rec = {"figure_id": "panel:%s/series:%s"
                       % (pid, s.get("name")),
                       "kind": "chart_series", "panel": pid, "role": role,
                       "chart_type": pspec.get("chart_type"),
                       "values": s.get("values"),
                       "unit": pspec.get("unit"),
                       "binding": {k: src.get(k) for k in
                                   ("mode", "source_file",
                                    "category_column", "value_column",
                                    "locator") if src.get(k)},
                       "quote": (src.get("quote") or "")[:200]}
                elements.append(rec)
        elif kind == "text":
            for i, b in enumerate(pspec.get("bullets") or []):
                rec = {"figure_id": "panel:%s/bullet:%d" % (pid, i),
                       "kind": "text_bullet", "panel": pid, "role": role,
                       "text": (b.get("text") or "")[:200],
                       "evidence_status": b.get("evidence_status",
                                                "material")}
                rec.update(ev_fields(b.get("evidence")))
                elements.append(rec)
    exports = None
    if args.export_report:
        er = read_json(args.export_report, default=None)
        if er:
            exports = {fmt: {"success": v.get("success"),
                             "tool": v.get("tool"),
                             "size_bytes": v.get("size_bytes"),
                             "dpi": v.get("dpi"),
                             "pixel_inspection":
                                 v.get("pixel_inspection")}
                       for fmt, v in (er.get("exports") or {}).items()}
    checks = None
    if args.check_report:
        cr = read_json(args.check_report, default=None)
        if cr:
            checks = {"status": cr.get("status"),
                      "n_errors": len(cr.get("errors") or []),
                      "n_warnings": len(cr.get("warnings") or []),
                      "stats": cr.get("stats")}
    cmap = {
        "ts": now_iso(),
        "figure_title": spec.get("title"),
        "spec_version": {"file": os.path.abspath(args.spec),
                         "frozen_by": "spec_resolved.json"},
        "elements": elements,
        "exports": exports,
        "compliance_checks": checks,
        "edit_records": os.path.abspath(args.edit_records)
                        if args.edit_records else None,
    }
    write_json(args.out, cmap)

    if args.change_records_out and not args.edit_records:
        rec = {
            "ts": now_iso(), "mode": "generate",
            "structure_preserved": True,
            "note": "graphical abstract deterministically composed from "
                    "ga_spec.json by build_ga.py (panel renderers: "
                    "build_figure.py / chart_std.py); no manual edits; "
                    "re-render from the same spec reproduces the same "
                    "structure",
            "ops_total": 0, "ops_applied": 0, "records": [],
        }
        write_json(args.change_records_out, rec)
    eprint("[cmap] elements=%d -> %s" % (len(elements), args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
