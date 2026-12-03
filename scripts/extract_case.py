#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage 1 - inspect the case and extract graphical-abstract materials.

Reads the *actual* input files (never labels), locates source materials
(papers / text), source data files, and any existing editable figure
sources, and writes into --outdir:

  summary.json     run status, backend used, material inventory, warnings
  case_info.json   case_id + output_contract fields (for later stages)
  materials.json   every input file with its role guess
  fulltext_<n>.md  text of each source document with <!-- pN --> markers
  datafiles.json   CSV/TSV/JSON data files: columns + sample rows
  sources.json     existing editable figure sources (SVG/drawio/XML)

Also writes an honest stub result.json into --output, an answers skeleton
to --answers, and a ga_spec skeleton (narrative + panels) to --spec.

Backend order for PDF text: pdftotext (poppler) -> PyMuPDF (fitz) -> pypdf.
Missing backends are recorded, never hidden.

Usage:
  python extract_case.py --case /input/case.json --input /input \
      --outdir /app/work/parsed --output /app/output \
      --answers /app/work/answers.json --spec /app/work/ga_spec.json
"""
import argparse
import csv
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (eprint, now_iso, read_json, read_text, write_json,
                    write_text)

TEXT_EXT = (".md", ".txt", ".tex")
DATA_EXT = (".csv", ".tsv")
EDIT_EXT = (".svg", ".drawio", ".xml")


def file_sha256(path, limit=64 * 1024 * 1024):
    """Content hash = the material's version fingerprint for review."""
    import hashlib
    try:
        if os.path.getsize(path) > limit:
            return None
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:  # noqa: BLE001
        return None


def _filled_json(path, key):
    """True when path holds a JSON object whose `key` is non-empty —
    i.e. the Agent already authored content that must not be
    overwritten by a skeleton."""
    if not path or not os.path.isfile(path):
        return False
    doc = read_json(path)
    if not isinstance(doc, dict):
        return False
    val = doc.get(key)
    return bool(val)


def find_files(root):
    out = []
    for base, _dirs, files in os.walk(root):
        for name in sorted(files):
            out.append(os.path.join(base, name))
    return sorted(out)


def probe_pdf_backends():
    backends = {}
    try:
        r = subprocess.run(["pdftotext", "-v"], capture_output=True,
                           timeout=20)
        backends["pdftotext"] = (r.returncode == 0
                                 or b"pdftotext" in (r.stderr or b""))
    except Exception as exc:
        backends["pdftotext"] = "unavailable: %s" % exc
    for mod, key in (("fitz", "pymupdf"), ("pypdf", "pypdf")):
        try:
            __import__(mod)
            backends[key] = True
        except Exception as exc:
            backends[key] = "unavailable: %s" % exc
    return backends


def extract_pdf_text(path, backends):
    """Return {'text': str, 'backend': str|None, 'pages': int}."""
    if backends.get("pdftotext") is True:
        try:
            r = subprocess.run(["pdftotext", "-layout", path, "-"],
                               capture_output=True, timeout=120)
            if r.returncode == 0 and r.stdout.strip():
                raw = r.stdout.decode("utf-8", "replace")
                parts = raw.split("\f")
                marked = []
                for i, part in enumerate(parts, start=1):
                    marked.append("<!-- p%d -->\n%s" % (i, part))
                return {"text": "\n".join(marked), "backend": "pdftotext",
                        "pages": len(parts)}
        except Exception as exc:
            eprint("[extract] pdftotext failed on %s: %s" % (path, exc))
    if backends.get("pymupdf") is True:
        try:
            import fitz
            doc = fitz.open(path)
            parts = []
            for i, page in enumerate(doc, start=1):
                parts.append("<!-- p%d -->\n%s" % (i, page.get_text()))
            doc.close()
            return {"text": "\n".join(parts), "backend": "pymupdf",
                    "pages": len(parts)}
        except Exception as exc:
            eprint("[extract] pymupdf failed on %s: %s" % (path, exc))
    if backends.get("pypdf") is True:
        try:
            from pypdf import PdfReader
            reader = PdfReader(path)
            parts = []
            for i, page in enumerate(reader.pages, start=1):
                parts.append("<!-- p%d -->\n%s"
                             % (i, page.extract_text() or ""))
            return {"text": "\n".join(parts), "backend": "pypdf",
                    "pages": len(parts)}
        except Exception as exc:
            eprint("[extract] pypdf failed on %s: %s" % (path, exc))
    return {"text": "", "backend": None, "pages": 0}


def guess_roles(paths, case):
    """Classify input files; return (materials, warnings)."""
    warnings = []
    materials = []
    for p in paths:
        low = p.lower()
        base = os.path.basename(p)
        role = "other"
        if base == "case.json":
            role = "case"
        elif base == "task.md":
            role = "task"
        elif "workorder" in base.lower() and low.endswith(".json"):
            role = "workorder"
        elif low.endswith(".pdf"):
            role = "source_pdf"
        elif low.endswith(EDIT_EXT):
            role = "editable_figure_source"
        elif low.endswith(DATA_EXT) or (
                low.endswith(".json") and base != "case.json"):
            role = "source_data"
        elif low.endswith(TEXT_EXT):
            role = "source_text"
        elif low.endswith((".png", ".jpg", ".jpeg", ".tif", ".tiff")):
            role = "bitmap_figure"
        elif low.endswith((".xlsx", ".xls", ".ods")):
            role = "source_data_binary"
        materials.append({"path": p, "role": role,
                          "size_bytes": os.path.getsize(p),
                          "sha256": file_sha256(p)})
    n_src = sum(1 for m in materials
                if m["role"] in ("source_pdf", "source_text"))
    if n_src == 0:
        warnings.append(
            "no source document (PDF/text) detected; if case.json embeds "
            "the study description it is dumped under case_fields/ - "
            "check it.")
    return materials, warnings


REL_RE = re.compile(
    r"activat|inhibit|bind|phosphorylat|secrete|express|recruit|block"
    r"|suppress|induc|reduc|increas|decreas|restor|promot|prevent"
    r"|transport|interact|signal|enhanc|abolish|knock|overexpress",
    re.I)
NUM_RE = re.compile(
    r"\d+(?:\.\d+)?\s*(?:%|fold|mm3|nM|µM|μM|mM|mg|ml|h|hours?|days?"
    r"|mice|weeks?|months?)\b|p\s*[<=>]\s*0?\.\d+", re.I)
PAGE_RE = re.compile(r"<!--\s*p(\d+)\s*-->")


def build_evidence_candidates(materials, per_doc=60):
    """Scan extracted fulltexts for relation/numeric sentences.

    Output rows: {source_file, locator, sentence} — sentences are cut
    from the EXACT text the checker searches, so copying them as
    evidence quotes hits verbatim by construction."""
    out = []
    for m in materials:
        src = m.get("extracted_to")
        base = os.path.basename(m.get("path") or "")
        if not src or not os.path.isfile(src):
            if m.get("role") == "case_embedded_text":
                src = m.get("path")
            else:
                continue
        raw = read_text(src, default="")
        page = "p1"
        count = 0
        # split into sentences on . ! ? 。 followed by space/newline
        for chunk in re.split(r"(?<=[.!?。])\s+", raw):
            pm = PAGE_RE.search(chunk)
            if pm:
                page = "p" + pm.group(1)
                chunk = PAGE_RE.sub(" ", chunk)
            sent = " ".join(chunk.split()).strip()
            if len(sent) < 25 or len(sent) > 400:
                continue
            if REL_RE.search(sent) or NUM_RE.search(sent):
                out.append({"source_file": base or os.path.basename(src),
                            "locator": page, "sentence": sent})
                count += 1
                if count >= per_doc:
                    break
    return out


def dump_case_fields(case, outdir):
    """Long strings embedded in case.json may BE the study description.
    Persist them so the agent reads real content instead of guessing."""
    records = []
    items = []

    def walk(prefix, obj, depth):
        if depth > 3:
            return
        if isinstance(obj, dict):
            for k, v in obj.items():
                walk("%s.%s" % (prefix, k) if prefix else str(k), v,
                     depth + 1)
        elif isinstance(obj, list):
            for i, v in enumerate(obj[:80]):
                walk("%s[%d]" % (prefix, i), v, depth + 1)
        elif isinstance(obj, str) and len(obj) >= 300:
            items.append((prefix, obj))

    walk("", case, 0)
    field_dir = os.path.join(outdir, "case_fields")
    for key, text in items:
        safe = re.sub(r"[^A-Za-z0-9_.\-\[\]]+", "_", key)[:80] or "field"
        path = os.path.join(field_dir, safe + ".md")
        write_text(path, text)
        records.append({"path": path, "role": "case_embedded_text",
                        "case_key": key, "size_bytes": len(text)})
    return records


def sniff_datafile(path):
    """Read header + first rows of a CSV/TSV/JSON data file."""
    rec = {"path": path, "kind": None, "columns": [], "n_rows": None,
           "sample_rows": [], "error": None}
    low = path.lower()
    try:
        if low.endswith((".csv", ".tsv")):
            delim = "\t" if low.endswith(".tsv") else ","
            with open(path, "r", encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f, delimiter=delim))
            rec["kind"] = "table"
            if rows:
                rec["columns"] = rows[0]
                rec["n_rows"] = max(0, len(rows) - 1)
                rec["sample_rows"] = rows[1:6]
        elif low.endswith(".json"):
            obj = read_json(path, default=None)
            rec["kind"] = "json"
            if isinstance(obj, list) and obj and isinstance(obj[0], dict):
                rec["columns"] = sorted(obj[0].keys())
                rec["n_rows"] = len(obj)
                rec["sample_rows"] = obj[:5]
            elif isinstance(obj, dict):
                rec["columns"] = list(obj.keys())[:50]
                rec["sample_rows"] = [str(obj)[:500]]
    except Exception as exc:
        rec["error"] = str(exc)
    return rec


ANSWERS_SKELETON = {
    "status": "partial",
    "result": {},
    "evidence": [],
    "sources": [],
    "uncertainties": ["run started; figure not built yet"],
    "human_confirm": [],
    "notes": "",
    "change_log": [],
}

_EVID = {"source_file": "", "locator": "p0 / Section",
         "quote": "verbatim snippet from the source"}

GA_SPEC_SKELETON = {
    "_doc": "Graphical abstract spec. Two parts: (1) narrative - the "
            "problem/method/result/conclusion story, each with a verbatim "
            "evidence quote; (2) panels[] - the canvas content in reading "
            "order (EMPTY HERE: author real panels from the materials; "
            "panel kinds mechanism | flow | chart | text, full vocabulary "
            "in templates/ga_spec.json and docs/ga_spec.md). Every "
            "entity, edge, plotted value and bullet needs evidence from "
            "the case materials (checker does verbatim/numeric hits).",
    "title": "",
    "mode": "generate",
    "canvas": {"width": 1200, "height": 760,
               "font_family": "Arial, Helvetica, sans-serif",
               "language": "en"},
    "layout": {"columns": 2},
    "narrative": {
        "problem": {"statement": "", "evidence": dict(_EVID)},
        "method": {"statement": "", "evidence": dict(_EVID)},
        "result": {"statement": "", "evidence": dict(_EVID)},
        "conclusion": {"statement": "", "evidence": dict(_EVID)},
    },
    # Deliberately EMPTY: the agent must author real panels from the
    # case materials (see templates/ga_spec.json for the vocabulary).
    # An unfilled skeleton therefore yields no figure at all instead of
    # a partial deliverable containing fabricated example content.
    "panels": [],
    "notes": ""
}


def stub_result(case, outdir):
    oc = case.get("output_contract") or case.get("output-contract") or {}
    if isinstance(oc, dict):
        fields = list(oc.keys())
    elif isinstance(oc, list):
        fields = [(i.get("name") if isinstance(i, dict) else i)
                  for i in oc]
        fields = [f for f in fields if f]
    else:
        fields = []
    case_id = (case.get("case_id") or case.get("id")
               or case.get("caseId") or "unknown_case")
    stub = {
        "case_id": case_id,
        "status": "partial",
        "result": {f: None for f in fields},
        "evidence": [],
        "sources": [],
        "uncertainties": ["stub written by extract_case.py; pipeline not "
                          "completed yet"],
        "human_confirm": [],
        "notes": "",
        "change_log": [{"ts": now_iso(),
                        "event": "honest stub result.json written"}],
    }
    write_json(os.path.join(outdir, "result.json"), stub)
    return case_id, fields


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--input", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--output", default=None)
    ap.add_argument("--answers", default=None)
    ap.add_argument("--spec", default=None)
    args = ap.parse_args(argv)

    case = read_json(args.case, default={}) or {}
    paths = find_files(args.input)
    materials, warnings = guess_roles(paths, case)
    materials.extend(dump_case_fields(case, args.outdir))

    backends = probe_pdf_backends()
    fulltexts = []
    datafiles = []
    editables = []
    bitmaps = []
    workorders = []
    idx = 0
    for m in materials:
        role, p = m["role"], m["path"]
        if role == "workorder":
            wo = read_json(p, default=None)
            out = os.path.join(args.outdir, "workorder_%d.json"
                               % (len(workorders) + 1))
            write_json(out, wo if wo is not None else
                       {"raw": read_text(p, default="")})
            m["extracted_to"] = out
            workorders.append(out)
        elif role == "source_pdf":
            idx += 1
            r = extract_pdf_text(p, backends)
            out = os.path.join(args.outdir, "fulltext_%d.md" % idx)
            if r["text"]:
                write_text(out, r["text"])
                m["extracted_to"] = out
                m["backend"] = r["backend"]
                m["pages"] = r["pages"]
                fulltexts.append(out)
            else:
                warnings.append("PDF text extraction failed for %s "
                                "(all backends)" % p)
                m["extracted_to"] = None
        elif role == "source_text":
            idx += 1
            out = os.path.join(args.outdir, "fulltext_%d.md" % idx)
            write_text(out, read_text(p, default=""))
            m["extracted_to"] = out
            m["backend"] = "direct-text"
            fulltexts.append(out)
        elif role == "case_embedded_text":
            fulltexts.append(p)
        elif role == "source_data":
            datafiles.append(sniff_datafile(p))
        elif role == "source_data_binary":
            warnings.append(
                "binary spreadsheet %s cannot be profiled without pandas; "
                "bind chart values with mode: quote (verbatim) or convert "
                "the relevant sheet to CSV/TSV first and record the "
                "conversion in uncertainties" % p)
            datafiles.append({"path": p, "kind": "binary-table",
                              "columns": [], "n_rows": None,
                              "sample_rows": [],
                              "error": "binary spreadsheet not profiled"})
        elif role == "editable_figure_source":
            editables.append(p)
        elif role == "bitmap_figure":
            bitmaps.append(p)

    task_md = read_text(os.path.join(args.input, "task.md"), default="")

    # evidence candidates: relation/numeric sentences with page locators,
    # so the agent can copy guaranteed-hitting quotes instead of
    # transcribing from the PDF (typography drift breaks verbatim match)
    candidates = build_evidence_candidates(materials)

    mode = "edit" if editables else "generate"
    if re.search(r"编辑|修改|改图|edit|modify|revise", task_md, re.I):
        if editables:
            mode = "edit"
        elif bitmaps:
            warnings.append(
                "task asks for editing but only bitmap figure(s) found; "
                "redraw as editable SVG and record the limitation.")
    if re.search(r"绘制|生成|画|generate|draw|create", task_md, re.I) \
            and not editables:
        mode = "generate"

    case_id, fields = ("unknown_case", [])
    if args.output:
        case_id, fields = stub_result(case, args.output)
    write_json(os.path.join(args.outdir, "case_info.json"), {
        "case_id": case_id, "output_contract_fields": fields,
        "mode": mode})
    write_json(os.path.join(args.outdir, "materials.json"), materials)
    write_json(os.path.join(args.outdir, "datafiles.json"), datafiles)
    write_json(os.path.join(args.outdir, "sources.json"), {
        "editable_sources": editables, "bitmap_figures": bitmaps})
    for i, c in enumerate(candidates):
        c["id"] = "C%d" % (i + 1)
    write_json(os.path.join(args.outdir, "evidence_candidates.json"),
               candidates)
    if args.answers and not _filled_json(args.answers, "result"):
        write_json(args.answers, ANSWERS_SKELETON)
    if args.spec and not _filled_json(args.spec, "panels"):
        # only seed the skeleton when no filled spec is present, so
        # re-running extraction (e.g. via run_case.py) never clobbers
        # the Agent's authored spec
        skel = dict(GA_SPEC_SKELETON)
        skel["mode"] = mode
        write_json(args.spec, skel)

    summary = {
        "ts": now_iso(), "case_id": case_id, "mode": mode,
        "output_contract_fields": fields,
        "pdf_backends": backends,
        "n_materials": len(materials),
        "n_fulltexts": len(fulltexts), "fulltexts": fulltexts,
        "n_datafiles": len(datafiles),
        "n_editable_sources": len(editables),
        "n_bitmap_figures": len(bitmaps),
        "n_workorders": len(workorders), "workorders": workorders,
        "n_evidence_candidates": len(candidates),
        "task_md_chars": len(task_md),
        "warnings": warnings,
    }
    write_json(os.path.join(args.outdir, "summary.json"), summary)
    eprint("[extract] case=%s mode=%s materials=%d fulltexts=%d data=%d "
           "editable=%d workorders=%d candidates=%d warnings=%d"
           % (case_id, mode, len(materials), len(fulltexts),
              len(datafiles), len(editables), len(workorders),
              len(candidates), len(warnings)))
    # explicit next-step hints: harness agents follow tool-output
    # instructions far more reliably than long manuals
    sk = os.path.dirname(os.path.abspath(__file__))
    eprint("[extract][next] 1. read %s and %s"
           % (os.path.join(args.outdir, "evidence_candidates.json"),
              os.path.join(args.outdir, "datafiles.json")))
    spec_hint = args.spec or "/app/work/ga_spec.json"
    eprint("[extract][next] 2. author %s per docs/ga_spec.md (copy quotes "
           "from evidence_candidates.json / fulltext_*.md)" % spec_hint)
    eprint("[extract][next] 3. python %s --case %s --input %s --work "
           "/app/work --output %s --spec %s"
           % (os.path.join(sk, "run_case.py"), args.case, args.input,
              args.output, spec_hint))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
