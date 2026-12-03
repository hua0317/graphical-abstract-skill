#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Graphical-abstract composer: ga_spec.json -> single-page layered SVG.

Pipeline per panel (deterministic, subprocess isolation):
  kind mechanism | flow  -> build_figure.py (compartment-constrained
                           mechanism renderer; 'flow' = same engine with
                           no compartments, i.e. process-flow layout)
  kind chart             -> chart_std.py (stdlib bar/line renderer with
                           source-bound values)
  kind text              -> rendered natively here (evidence-bound bullets)

Panels are then composed onto one canvas in READING ORDER (panels[]
array order), each wrapped in <g id="panel:<pid>"> with namespaced
internal ids, a role chip (PROBLEM/METHOD/RESULT/CONCLUSION) and a panel
title; chevron connectors show the reading direction. The composition is
a pure function of ga_spec.json: same spec -> same SVG structure.

Outputs in --outdir:
  figure.svg         master single-page editable source
  layout_ga.json     cell geometry, scales, panel artifact paths
  spec_resolved.json frozen copy of the spec (reproducibility anchor)

Usage:
  python build_ga.py --spec /app/work/ga_spec.json --outdir /app/work/figure
"""
import argparse
import math
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import eprint, read_json, write_json
from build_figure import esc, text_w

ROLES = ("problem", "method", "result", "conclusion")
ROLE_LABEL = {"problem": "PROBLEM", "method": "METHOD",
              "result": "RESULT", "conclusion": "CONCLUSION"}
ROLE_COLOR = {"problem": "#6A3D9A", "method": "#1B7837",
              "result": "#B2182B", "conclusion": "#2166AC"}
PANEL_KINDS = ("mechanism", "flow", "chart", "text")
TITLE_H = 44
ROLE_H = 22
PAD = 14
FS = 11
FS_SMALL = 9


def wrap_text(text, max_w, fs=FS):
    words = str(text).split()
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if text_w(trial, fs) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def render_text_panel(pid, pspec, font):
    """Native bullet panel; every bullet carries evidence (checked by
    check_ga.py against the corpus). Height grows with content so
    bullets never overflow the panel canvas."""
    W = 520
    bullets = list(pspec.get("bullets") or [])
    wrapped = [wrap_text(b.get("text") or "", W - 60, FS)
               for b in bullets]
    H = max(90, 30 + sum(len(lines) * 17 + 8 for lines in wrapped) + 10)
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
        'viewBox="0 0 %d %d">' % (W, H, W, H),
        '<rect id="text-bg" x="0" y="0" width="%d" height="%d" '
        'fill="#FFFFFF"/>' % (W, H),
        '<g id="text:%s">' % esc(pid),
    ]
    y = 30
    for i, lines in enumerate(wrapped):
        parts.append('<circle id="bullet-dot:%s:%d" cx="22" cy="%.1f" '
                     'r="3.2" fill="#444444"/>' % (esc(pid), i, y - 3.5))
        for ln in lines:
            parts.append('<text id="bullet:%s:%d" x="36" y="%.1f" '
                         'font-size="%d" font-family="%s" fill="#1A1A1A">'
                         '%s</text>'
                         % (esc(pid), i, y, FS, esc(font), esc(ln)))
            y += 17
        y += 8
    parts.append('</g></svg>')
    return "\n".join(parts), W, H


def namespace_ids(inner, ns):
    inner = re.sub(r'id="([^"]+)"', lambda m: 'id="%s%s"' % (ns, m.group(1)),
                   inner)
    inner = re.sub(r'url\(#([^)]+)\)', lambda m: 'url(#%s%s)' % (ns,
                   m.group(1)), inner)
    inner = re.sub(r'href="#([^"]+)"', lambda m: 'href="#%s%s"' % (ns,
                   m.group(1)), inner)
    return inner


def svg_inner(svg_text):
    m = re.search(r"<svg[^>]*>", svg_text)
    start = m.end() if m else 0
    end = svg_text.rfind("</svg>")
    if end < 0:
        end = len(svg_text)
    return svg_text[start:end]


def svg_size(svg_text):
    m = re.search(r'<svg[^>]*width="([\d.]+)"[^>]*height="([\d.]+)"',
                  svg_text)
    if not m:
        return 400.0, 300.0
    return float(m.group(1)), float(m.group(2))


def run(cmd, what):
    # bytes + explicit decode: child output may contain quotes with
    # characters outside the console codepage (e.g. GBK on Windows)
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable] + cmd, capture_output=True,
                       timeout=300, env=env)
    err = (r.stderr or b"").decode("utf-8", "replace")
    for ln in err.strip().splitlines():
        eprint("[ga][%s] %s" % (what, ln))
    if r.returncode != 0:
        eprint("[ga][error] %s renderer exited %d" % (what, r.returncode))
        return False
    return True


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--outdir", required=True)
    args = ap.parse_args(argv)

    spec = read_json(args.spec, default=None)
    if spec is None:
        eprint("[ga] cannot read spec: %s" % args.spec)
        return 2
    os.makedirs(args.outdir, exist_ok=True)
    script_dir = os.path.dirname(os.path.abspath(__file__))
    cv = spec.get("canvas") or {}
    CW = int(cv.get("width") or 1200)
    CHh = int(cv.get("height") or 760)
    font = cv.get("font_family") or "Arial, Helvetica, sans-serif"
    panels = list(spec.get("panels") or [])
    warnings = []
    if not panels:
        eprint("[ga] spec has no panels")
        return 2

    # --- render each panel -------------------------------------------------
    panels_dir = os.path.join(os.path.dirname(os.path.abspath(args.spec)),
                              "panels")
    os.makedirs(panels_dir, exist_ok=True)
    rendered = []   # {pid, kind, role, title, svg_text, w, h, artifacts}
    for idx, p in enumerate(panels):
        pid = p.get("id") or "panel-%d" % (idx + 1)
        kind = p.get("kind") or "mechanism"
        role = p.get("role") or ""
        ptitle = p.get("title") or ""
        pspec = p.get("spec") or {}
        pdir = os.path.join(panels_dir, pid)
        os.makedirs(pdir, exist_ok=True)
        artifacts = {"dir": os.path.abspath(pdir)}
        if kind in ("mechanism", "flow"):
            sub = dict(pspec)
            sub.setdefault("canvas", {"width": 900, "height": 560,
                                      "font_family": font})
            if kind == "flow":
                sub["compartments"] = []
            sub_path = os.path.join(pdir, "spec.json")
            write_json(sub_path, sub)
            ok = run([os.path.join(script_dir, "build_figure.py"),
                      "--spec", sub_path, "--outdir", pdir,
                      "--svg-name", "panel.svg"], pid)
            if not ok:
                return 2
            svg_path = os.path.join(pdir, "panel.svg")
            artifacts.update({"spec": sub_path,
                              "layout": os.path.join(pdir, "layout.json")})
        elif kind == "chart":
            sub_path = os.path.join(pdir, "spec.json")
            write_json(sub_path, pspec)
            ok = run([os.path.join(script_dir, "chart_std.py"),
                      "--spec", sub_path, "--outdir", pdir,
                      "--pid", pid, "--font", font], pid)
            if not ok:
                return 2
            svg_path = os.path.join(pdir, "panel.svg")
            artifacts.update({"spec": sub_path,
                              "chart_data": os.path.join(pdir,
                                                         "chart_data.json")})
        elif kind == "text":
            svg_text, _w, _h = render_text_panel(pid, pspec, font)
            svg_path = os.path.join(pdir, "panel.svg")
            with open(svg_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(svg_text + "\n")
            sub_path = os.path.join(pdir, "spec.json")
            write_json(sub_path, pspec)
            artifacts["spec"] = sub_path
        else:
            eprint("[ga] panel %s: unknown kind '%s'" % (pid, kind))
            return 2
        with open(svg_path, "r", encoding="utf-8") as f:
            svg_text = f.read()
        w, h = svg_size(svg_text)
        if role not in ROLES:
            warnings.append("panel %s: role '%s' not in %s"
                            % (pid, role, "/".join(ROLES)))
        rendered.append({"id": pid, "kind": kind, "role": role,
                         "title": ptitle, "svg": svg_text, "w": w, "h": h,
                         "artifacts": artifacts})

    # --- deterministic grid layout in reading order ------------------------
    # Optional weights (spec.layout.weights, per-panel, reading order):
    # a graphical abstract needs ONE dominant element; give the key panel
    # a larger share, e.g. [1, 2] or [1, 1, 2]. Without weights the grid
    # is uniform (still valid, but the hierarchy gate will warn).
    n = len(rendered)
    layout_opt = spec.get("layout") or {}
    cols = int(layout_opt.get("columns") or 0)
    if cols <= 0:
        cols = 1 if n == 1 else (2 if n <= 4 else 3)
    cols = min(cols, n)
    rows = int(math.ceil(n / float(cols)))
    weights = layout_opt.get("weights")
    if not isinstance(weights, list) or len(weights) != n:
        weights = [1.0] * n
    try:
        weights = [float(w) if float(w) > 0 else 1.0 for w in weights]
    except (TypeError, ValueError):
        weights = [1.0] * n
    cells = []
    for r in range(rows):
        idx = [i for i in range(n) if i // cols == r]
        row_w = [weights[i] for i in idx]
        tot = sum(row_w)
        avail = CW - PAD * (len(idx) + 1)
        cell_h = (CHh - TITLE_H - PAD * (rows + 1)) / rows
        widths = [avail * w / tot for w in row_w]
        used = sum(widths) + PAD * (len(idx) - 1)
        # center a short last row instead of leaving a trailing gap
        shift = (CW - 2 * PAD - used) / 2.0 if len(idx) < cols else 0.0
        x0 = PAD + shift
        for j, i in enumerate(idx):
            p = rendered[i]
            cell_w = widths[j]
            y0 = TITLE_H + PAD + r * (cell_h + PAD)
            avail_w = cell_w
            avail_h = cell_h - ROLE_H - 6
            s = min(avail_w / p["w"], avail_h / p["h"])
            s = min(s, 1.0)  # never upscale: keeps text readable
            if s < 0.55:
                warnings.append(
                    "panel %s scaled to %.2f (<0.55): text may be too "
                    "small; enlarge canvas, reduce panel content or "
                    "increase its share" % (p["id"], s))
            ox = x0 + (cell_w - p["w"] * s) / 2.0
            oy = y0 + ROLE_H + 6 + (avail_h - p["h"] * s) / 2.0
            cells.append({"panel": p["id"], "row": r, "col": j,
                          "x": x0, "y": y0, "w": cell_w, "h": cell_h,
                          "scale": round(s, 4), "ox": round(ox, 2),
                          "oy": round(oy, 2),
                          # panel-intrinsic geometry + identity, so the
                          # matplotlib fallback can re-render the master
                          # page without parsing SVG
                          "kind": p["kind"], "role": p["role"],
                          "title": p["title"], "pw": p["w"],
                          "ph": p["h"], "dir": p["artifacts"].get("dir"),
                          "weight": row_w[j]})
            x0 += cell_w + PAD

    # --- emit master SVG ---------------------------------------------------
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
        'viewBox="0 0 %d %d">' % (CW, CHh, CW, CHh),
        '<defs><marker id="ga-arrow" viewBox="0 0 10 10" refX="8" refY="5" '
        'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        '<path d="M 0 0 L 10 5 L 0 10 z" fill="#888888"/></marker></defs>',
        '<rect id="ga-canvas-bg" x="0" y="0" width="%d" height="%d" '
        'fill="#FFFFFF"/>' % (CW, CHh),
    ]
    title = spec.get("title") or ""
    if title:
        parts.append('<text id="ga-title" x="%d" y="28" text-anchor="middle" '
                     'font-size="17" font-weight="bold" font-family="%s" '
                     'fill="#111111">%s</text>'
                     % (CW // 2, esc(font), esc(title)))
    parts.append('<g id="layer-panels">')
    for i, (p, cell) in enumerate(zip(rendered, cells)):
        ns = "p%d_" % i
        inner = namespace_ids(svg_inner(p["svg"]), ns)
        # cell frame + role chip + panel title
        parts.append('<g id="cell:%s">' % esc(p["id"]))
        parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" '
                     'fill="none" stroke="#DDDDDD" stroke-width="1" rx="6"/>'
                     % (cell["x"], cell["y"], cell["w"], cell["h"]))
        role = p["role"] if p["role"] in ROLES else "problem"
        chip = ROLE_LABEL[role]
        chip_w = text_w(chip, FS_SMALL) + 16
        parts.append('<rect id="role:%s" x="%.1f" y="%.1f" width="%.1f" '
                     'height="16" rx="8" fill="%s"/>'
                     % (esc(p["id"]), cell["x"] + 8, cell["y"] + 4,
                        chip_w, ROLE_COLOR[role]))
        parts.append('<text id="role-label:%s" x="%.1f" y="%.1f" '
                     'font-size="%d" font-family="%s" fill="#FFFFFF" '
                     'font-weight="bold">%s</text>'
                     % (esc(p["id"]), cell["x"] + 16, cell["y"] + 16,
                        FS_SMALL, esc(font), chip))
        if p["title"]:
            parts.append('<text id="panel-title:%s" x="%.1f" y="%.1f" '
                         'font-size="%d" font-family="%s" fill="#333333" '
                         'font-weight="bold">%s</text>'
                         % (esc(p["id"]), cell["x"] + 16 + chip_w + 8,
                            cell["y"] + 16, FS, esc(font),
                            esc(p["title"])))
        parts.append('</g>')
        parts.append('<g id="panel:%s" transform="translate(%.2f %.2f) '
                     'scale(%.4f)">%s</g>'
                     % (esc(p["id"]), cell["ox"], cell["oy"],
                        cell["scale"], inner))
    parts.append('</g>')
    # reading-order connectors between consecutive panels
    parts.append('<g id="layer-reading-order">')
    for i in range(len(cells) - 1):
        a, b = cells[i], cells[i + 1]
        if a["row"] == b["row"]:
            x1 = a["x"] + a["w"] + 2
            y1 = a["y"] + a["h"] / 2.0
            x2 = b["x"] - 2
            y2 = y1
        else:
            x1 = a["x"] + a["w"] / 2.0
            y1 = a["y"] + a["h"] + 2
            x2 = x1
            y2 = b["y"] - 2
        parts.append('<line id="flow:%d-%d" x1="%.1f" y1="%.1f" x2="%.1f" '
                     'y2="%.1f" stroke="#888888" stroke-width="1.6" '
                     'marker-end="url(#ga-arrow)"/>'
                     % (i, i + 1, x1, y1, x2, y2))
    parts.append('</g>')
    # optional evidence-bound scale bar (rubric auxiliary info; only drawn
    # when declared in the spec, with verbatim evidence checked by
    # check_ga.py)
    sb = spec.get("scale_bar")
    if sb and (sb.get("label") or "").strip():
        parts.append('<g id="scale-bar">')
        parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" '
                     'stroke="#333333" stroke-width="2.5"/>'
                     % (CW - 160, CHh - 14, CW - 40, CHh - 14))
        parts.append('<text id="scale-bar-label" x="%d" y="%d" '
                     'text-anchor="middle" font-size="%d" font-family="%s" '
                     'fill="#333333">%s</text>'
                     % (CW - 100, CHh - 22, FS_SMALL, esc(font),
                        esc(sb["label"])))
        parts.append('</g>')
    parts.append('</svg>')
    svg = "\n".join(parts)
    svg_path = os.path.join(args.outdir, "figure.svg")
    with open(svg_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(svg + "\n")

    write_json(os.path.join(args.outdir, "layout_ga.json"), {
        "canvas": {"width": CW, "height": CHh, "font_family": font,
                   "title": spec.get("title") or ""},
        "grid": {"columns": cols, "rows": rows},
        "cells": cells,
        "scale_bar": (spec.get("scale_bar") or {}).get("label") or None,
        "panels": [{"id": p["id"], "kind": p["kind"], "role": p["role"],
                    "title": p["title"], "artifacts": p["artifacts"]}
                   for p in rendered],
        "warnings": warnings,
    })
    write_json(os.path.join(args.outdir, "spec_resolved.json"), spec)
    eprint("[ga] panels=%d grid=%dx%d canvas=%dx%d -> %s (warnings=%d)"
           % (n, cols, rows, CW, CHh, svg_path, len(warnings)))
    for w in warnings:
        eprint("[ga][warn] %s" % w)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
