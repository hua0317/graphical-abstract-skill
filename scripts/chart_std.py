#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Chart panel renderer (pure standard library) for graphical abstracts.

Renders a bar or line chart from a declarative chart spec into a
self-contained, editable SVG panel (real <text> elements, semantic ids),
plus chart_data.json recording every value and its source binding for
the independent checker (check_ga.py) to re-verify against the raw
source files.

Determinism: identical spec -> identical SVG (no randomness, no
environment-dependent fonts beyond the declared family).

Value binding contract (enforced by check_ga.py, not here):
  series[].source = {
    "mode": "table",           # recompute from a CSV/TSV/JSON table
    "source_file": "expr.csv",
    "category_column": "treatment",
    "value_column": "GeneX"
  }
  or
  series[].source = {
    "mode": "quote",           # verbatim snippet containing the values
    "source_file": "paper.pdf",
    "locator": "p4 / Results",
    "quote": "... verbatim ..."
  }

Usage:
  python chart_std.py --spec /app/work/panels/p2/spec.json \
      --outdir /app/work/panels/p2 --pid p2-chart
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import eprint, read_json, write_json

PALETTE = ["#2166AC", "#B2182B", "#1B7837", "#7570B3", "#E08214",
           "#666666"]
FS = 11
FS_SMALL = 9
CW, CH = 560, 400           # panel-internal canvas
ML, MR, MT, MB = 72, 18, 34, 78


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def text_w(s, fs=FS):
    """Deterministic approximate text width (matches build_figure)."""
    w = 0.0
    for ch in str(s):
        w += fs * (1.0 if ord(ch) > 0x2E7F else 0.62)
    return w


def fmt_num(v):
    if isinstance(v, float) and v == int(v) and abs(v) < 1e15:
        return str(int(v))
    return "%g" % v


def nice_step(raw):
    if raw <= 0 or not math.isfinite(raw):
        return 1.0
    exp = math.floor(math.log10(raw))
    f = raw / 10.0 ** exp
    for m in (1.0, 2.0, 2.5, 5.0, 10.0):
        if f <= m:
            return m * 10.0 ** exp
    return 10.0 ** (exp + 1)


def nice_ticks(vmin, vmax, target=5):
    if vmax <= vmin:
        vmax = vmin + 1.0
    step = nice_step((vmax - vmin) / target)
    lo = math.floor(vmin / step) * step
    hi = math.ceil(vmax / step) * step
    ticks = []
    t = lo
    while t <= hi + step * 1e-9:
        ticks.append(round(t, 10))
        t += step
    return lo, hi, ticks


def layout_chart(spec):
    """Resolve geometry; returns dict used by both SVG emission and the
    validation payload."""
    ctype = spec.get("chart_type") or "bar"
    cats = list(spec.get("categories") or [])
    series = list(spec.get("series") or [])
    warnings = []
    if not cats:
        warnings.append("chart has no categories")
    if not series:
        warnings.append("chart has no series")
    all_vals = [float(v) for s in series for v in (s.get("values") or [])
                if v is not None]
    vmax = max(all_vals) if all_vals else 1.0
    vmin = min(all_vals + [0.0]) if ctype == "bar" else (
        min(all_vals) if all_vals else 0.0)
    if ctype == "line" and vmin > 0:
        vmin = 0.0
    lo, hi, ticks = nice_ticks(vmin, vmax)
    pw = CW - ML - MR                     # plot width
    ph = CH - MT - MB                     # plot height
    for i, s in enumerate(series):
        s["color"] = s.get("color") or PALETTE[i % len(PALETTE)]
        vals = list(s.get("values") or [])
        if len(vals) != len(cats):
            warnings.append("series '%s' has %d values for %d categories"
                            % (s.get("name"), len(vals), len(cats)))
    return {"chart_type": ctype, "categories": cats, "series": series,
            "y_lo": lo, "y_hi": hi, "ticks": ticks, "pw": pw, "ph": ph,
            "warnings": warnings,
            "x_label": spec.get("x_label") or "",
            "y_label": spec.get("y_label") or "",
            "unit": spec.get("unit") or "",
            "title": spec.get("title") or "",
            "value_labels": bool(spec.get("value_labels"))}


def y_of(v, lay):
    lo, hi, ph = lay["y_lo"], lay["y_hi"], lay["ph"]
    return MT + ph - (float(v) - lo) / (hi - lo) * ph


def render_chart_svg(pid, lay, font):
    ctype = lay["chart_type"]
    cats = lay["categories"]
    series = lay["series"]
    n, m = len(cats), len(series)
    pw, ph = lay["pw"], lay["ph"]
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
        'viewBox="0 0 %d %d">' % (CW, CH, CW, CH),
        '<rect id="chart-bg" x="0" y="0" width="%d" height="%d" '
        'fill="#FFFFFF"/>' % (CW, CH),
        '<g id="chart:%s">' % esc(pid),
    ]
    if lay["title"]:
        parts.append('<text id="chart-title:%s" x="%d" y="18" '
                     'text-anchor="middle" font-size="12" font-weight="bold" '
                     'font-family="%s">%s</text>'
                     % (esc(pid), CW // 2, esc(font), esc(lay["title"])))
    # axes + gridlines
    parts.append('<g id="axes:%s">' % esc(pid))
    parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#333333" '
                 'stroke-width="1"/>' % (ML, MT, ML, MT + ph))
    parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#333333" '
                 'stroke-width="1"/>' % (ML, MT + ph, ML + pw, MT + ph))
    for t in lay["ticks"]:
        y = y_of(t, lay)
        parts.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" '
                     'stroke="#E3E3E3" stroke-width="0.8"/>'
                     % (ML, y, ML + pw, y))
        parts.append('<text id="ytick:%s:%s" x="%d" y="%.1f" '
                     'text-anchor="end" font-size="%d" font-family="%s" '
                     'fill="#444444">%s</text>'
                     % (esc(pid), esc(fmt_num(t)), ML - 6, y + 3.5,
                        FS_SMALL, esc(font), esc(fmt_num(t))))
    parts.append('</g>')
    # data layer
    slot = pw / max(n, 1)
    if ctype == "bar":
        bw = min(slot * 0.7 / max(m, 1), 60.0)
        y0 = y_of(0.0, lay)
        for si, s in enumerate(series):
            for ci, cat in enumerate(cats):
                vals = s.get("values") or []
                if ci >= len(vals) or vals[ci] is None:
                    continue
                v = float(vals[ci])
                cx = ML + slot * ci + slot / 2.0
                x = cx - (bw * m) / 2.0 + bw * si
                y = min(y_of(v, lay), y0)
                h = abs(y0 - y_of(v, lay))
                parts.append('<rect id="bar:%s:s%d:c%d" x="%.1f" y="%.1f" '
                             'width="%.1f" height="%.1f" fill="%s" '
                             'stroke="#333333" stroke-width="0.5"/>'
                             % (esc(pid), si, ci, x, y, bw, max(h, 0.5),
                                esc(s["color"])))
                if lay["value_labels"]:
                    parts.append('<text id="vlab:%s:s%d:c%d" x="%.1f" '
                                 'y="%.1f" text-anchor="middle" '
                                 'font-size="%d" font-family="%s" '
                                 'fill="#222222">%s</text>'
                                 % (esc(pid), si, ci, x + bw / 2.0,
                                    y - 3, FS_SMALL, esc(font),
                                    esc(fmt_num(v))))
    else:  # line
        for si, s in enumerate(series):
            pts = []
            for ci, cat in enumerate(cats):
                vals = s.get("values") or []
                if ci >= len(vals) or vals[ci] is None:
                    continue
                cx = ML + slot * ci + slot / 2.0
                pts.append((cx, y_of(float(vals[ci]), lay), ci,
                            float(vals[ci])))
            path = " ".join("%.1f,%.1f" % (x, y) for x, y, _c, _v in pts)
            parts.append('<polyline id="series:%s:s%d" points="%s" '
                         'fill="none" stroke="%s" stroke-width="2"/>'
                         % (esc(pid), si, path, esc(s["color"])))
            for x, y, ci, v in pts:
                parts.append('<circle id="point:%s:s%d:c%d" cx="%.1f" '
                             'cy="%.1f" r="3" fill="%s"/>'
                             % (esc(pid), si, ci, x, y, esc(s["color"])))
                if lay["value_labels"]:
                    parts.append('<text id="vlab:%s:s%d:c%d" x="%.1f" '
                                 'y="%.1f" text-anchor="middle" '
                                 'font-size="%d" font-family="%s" '
                                 'fill="#222222">%s</text>'
                                 % (esc(pid), si, ci, x, y - 6, FS_SMALL,
                                    esc(font), esc(fmt_num(v))))
    # category labels (truncate to the slot width so neighbours never
    # overlap; the full label stays in chart_data.json and the element id)
    for ci, cat in enumerate(cats):
        cx = ML + slot * ci + slot / 2.0
        shown = cat
        max_chars = max(2, int((slot - 4) / (FS_SMALL * 0.62)))
        if len(shown) > max_chars:
            shown = shown[:max_chars - 1] + "…"
            lay["warnings"].append(
                "category label truncated on canvas: '%s' -> '%s' "
                "(full label preserved in chart_data.json)"
                % (cat, shown))
        parts.append('<text id="xtick:%s:c%d" x="%.1f" y="%d" '
                     'text-anchor="middle" font-size="%d" font-family="%s" '
                     'fill="#333333">%s</text>'
                     % (esc(pid), ci, cx, MT + ph + 14, FS_SMALL,
                        esc(font), esc(shown)))
    # axis titles (unit appended to y label by construction -> legend-free
    # unit consistency)
    ylab = lay["y_label"] + (" (%s)" % lay["unit"] if lay["unit"] else "")
    if ylab:
        parts.append('<text id="ylabel:%s" x="14" y="%.1f" '
                     'text-anchor="middle" font-size="%d" font-family="%s" '
                     'fill="#222222" transform="rotate(-90 14 %.1f)">'
                     '%s</text>'
                     % (esc(pid), MT + ph / 2.0, FS, esc(font),
                        MT + ph / 2.0, esc(ylab)))
    if lay["x_label"]:
        parts.append('<text id="xlabel:%s" x="%.1f" y="%d" '
                     'text-anchor="middle" font-size="%d" font-family="%s" '
                     'fill="#222222">%s</text>'
                     % (esc(pid), ML + pw / 2.0, MT + ph + 30, FS,
                        esc(font), esc(lay["x_label"])))
    # legend (auto from series; single unnamed series -> legend omitted and
    # recorded as such)
    named = [s for s in series if s.get("name")]
    if len(named) > 1 or (len(named) == 1 and len(series) > 1):
        lx = ML + 6
        ly = CH - 12
        parts.append('<g id="legend:%s">' % esc(pid))
        for s in named:
            parts.append('<rect id="legend-swatch:%s:%s" x="%.1f" y="%.1f" '
                         'width="10" height="10" fill="%s"/>'
                         % (esc(pid), esc(s["name"]), lx, ly - 9,
                            esc(s["color"])))
            parts.append('<text id="legend:%s:%s" x="%.1f" y="%.1f" '
                         'font-size="%d" font-family="%s" fill="#222222">'
                         '%s</text>'
                         % (esc(pid), esc(s["name"]), lx + 14, ly,
                            FS_SMALL, esc(font), esc(s["name"])))
            lx += 14 + text_w(s["name"], FS_SMALL) + 22
        parts.append('</g>')
    parts.append('</g>')
    parts.append('</svg>')
    return "\n".join(parts)


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--pid", required=True)
    ap.add_argument("--font", default="Arial, Helvetica, sans-serif")
    args = ap.parse_args(argv)

    spec = read_json(args.spec, default=None)
    if spec is None:
        eprint("[chart] cannot read spec: %s" % args.spec)
        return 2
    os.makedirs(args.outdir, exist_ok=True)
    lay = layout_chart(spec)
    svg = render_chart_svg(args.pid, lay, args.font)
    svg_path = os.path.join(args.outdir, "panel.svg")
    with open(svg_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(svg + "\n")
    payload = {
        "panel": args.pid,
        "chart_type": lay["chart_type"],
        "categories": lay["categories"],
        "series": [{"name": s.get("name"), "color": s["color"],
                    "values": s.get("values"),
                    "value_strings": [fmt_num(v) for v in
                                      (s.get("values") or [])
                                      if v is not None],
                    "source": s.get("source")}
                   for s in lay["series"]],
        "x_label": lay["x_label"], "y_label": lay["y_label"],
        "unit": lay["unit"],
        "y_domain": [lay["y_lo"], lay["y_hi"]],
        "evidence": spec.get("evidence"),
        "svg": os.path.abspath(svg_path),
        "warnings": lay["warnings"],
    }
    write_json(os.path.join(args.outdir, "chart_data.json"), payload)
    eprint("[chart] pid=%s type=%s series=%d cats=%d -> %s (warnings=%d)"
           % (args.pid, lay["chart_type"], len(lay["series"]),
              len(lay["categories"]), svg_path, len(lay["warnings"])))
    for w in lay["warnings"]:
        eprint("[chart][warn] %s" % w)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
