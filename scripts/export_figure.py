#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage 3b - export the SVG figure to PNG/PDF through a probe chain.

Probe order: cairosvg -> rsvg-convert -> inkscape -> chromium headless ->
matplotlib fallback (simplified re-render from layout.json; clearly
recorded as a fallback preview). Every step's outcome is written to
export_report.json; if the whole chain fails for a format, that failure
is recorded honestly - the SVG is NEVER renamed to fake an export.

Usage:
  python export_figure.py --svg /app/work/figure/figure.svg \
      --outdir /app/work/figure --formats png,pdf [--dpi 300]
"""
import argparse
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import eprint, now_iso, read_json, write_json

CHROMIUM_NAMES = ("chromium", "chromium-browser", "google-chrome",
                  "google-chrome-stable", "chrome", "msedge", "edge")

CHROMIUM_PATHS = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "/usr/bin/chromium", "/usr/bin/chromium-browser",
    "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable",
    "/opt/google/chrome/chrome",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
)

SOFFICE_PATHS = (
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    "/usr/bin/soffice", "/usr/bin/libreoffice",
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
)


def try_soffice(svg, out, fmt, dpi):
    """LibreOffice headless: svg -> pdf directly, or svg -> pdf then
    pdftoppm -> png (the office-renderer + pdf-render-tool chain of the
    runtime contract)."""
    exe = None
    for name in ("soffice", "libreoffice"):
        exe = which(name)
        if exe:
            break
    if not exe:
        for p in SOFFICE_PATHS:
            if os.path.isfile(p):
                exe = p
                break
    if not exe:
        return None, "soffice not found"
    try:
        tmpdir = os.path.dirname(os.path.abspath(out))
        if fmt == "pdf":
            r = subprocess.run(
                [exe, "--headless", "--convert-to", "pdf",
                 "--outdir", tmpdir, svg],
                capture_output=True, timeout=180)
            pdf = os.path.join(
                tmpdir,
                os.path.splitext(os.path.basename(svg))[0] + ".pdf")
            if os.path.isfile(pdf):
                if os.path.abspath(pdf) != os.path.abspath(out):
                    import shutil as _sh
                    _sh.move(pdf, out)
                return "soffice", None
            return None, "soffice rc=%d %s" % (
                r.returncode, (r.stderr or b"")[:160])
        # png via pdf + pdftoppm
        r = subprocess.run(
            [exe, "--headless", "--convert-to", "pdf",
             "--outdir", tmpdir, svg],
            capture_output=True, timeout=180)
        pdf = os.path.join(
            tmpdir,
            os.path.splitext(os.path.basename(svg))[0] + ".pdf")
        if not os.path.isfile(pdf):
            return None, "soffice pdf rc=%d %s" % (
                r.returncode, (r.stderr or b"")[:160])
        ppm = which("pdftoppm")
        if not ppm:
            return None, "soffice made pdf but pdftoppm not found"
        base = out[:-4] if out.lower().endswith(".png") else out
        r = subprocess.run([ppm, "-r", str(dpi), "-png", pdf, base],
                           capture_output=True, timeout=180)
        cand = base + "-1.png"
        if os.path.isfile(cand):
            import shutil as _sh
            _sh.move(cand, out)
            try:
                os.remove(pdf)
            except OSError:
                pass
            return "soffice+pdftoppm", None
        return None, "pdftoppm rc=%d" % r.returncode
    except Exception as exc:
        return None, "soffice failed: %s" % exc


def which(name):
    return shutil.which(name)


def try_cairosvg(svg, out, fmt, dpi):
    try:
        import cairosvg
    except Exception as exc:
        return None, "cairosvg unavailable: %s" % exc
    try:
        if fmt == "png":
            cairosvg.svg2png(url=svg, write_to=out, dpi=dpi)
        else:
            cairosvg.svg2pdf(url=svg, write_to=out)
        return "cairosvg", None
    except Exception as exc:
        return None, "cairosvg failed: %s" % exc


def try_rsvg(svg, out, fmt, dpi):
    exe = which("rsvg-convert")
    if not exe:
        return None, "rsvg-convert not found"
    if fmt != "png":
        return None, "rsvg-convert pdf unsupported in this chain"
    try:
        r = subprocess.run([exe, "-f", "png", "-d", str(dpi), "-p",
                            str(dpi), "-o", out, svg],
                           capture_output=True, timeout=120)
        if r.returncode == 0 and os.path.isfile(out):
            return "rsvg-convert", None
        return None, "rsvg-convert rc=%d %s" % (
            r.returncode, (r.stderr or b"")[:200])
    except Exception as exc:
        return None, "rsvg-convert failed: %s" % exc


def try_inkscape(svg, out, fmt, dpi):
    exe = which("inkscape")
    if not exe:
        return None, "inkscape not found"
    try:
        if fmt == "png":
            cmd = [exe, svg, "--export-type=png",
                   "--export-filename=%s" % out, "--export-dpi=%d" % dpi]
        else:
            cmd = [exe, svg, "--export-type=pdf",
                   "--export-filename=%s" % out]
        r = subprocess.run(cmd, capture_output=True, timeout=180)
        if r.returncode == 0 and os.path.isfile(out):
            return "inkscape", None
        return None, "inkscape rc=%d %s" % (
            r.returncode, (r.stderr or b"")[:200])
    except Exception as exc:
        return None, "inkscape failed: %s" % exc


def try_chromium(svg, out, fmt, dpi):
    exe = None
    for name in CHROMIUM_NAMES:
        exe = which(name)
        if exe:
            break
    if not exe:
        for p in CHROMIUM_PATHS:
            if os.path.isfile(p):
                exe = p
                break
    if not exe:
        return None, "no chromium-family browser found"
    try:
        url = "file://" + os.path.abspath(svg).replace(os.sep, "/")
        if fmt == "png":
            cmd = [exe, "--headless", "--disable-gpu",
                   "--screenshot=%s" % os.path.abspath(out),
                   "--window-size=1400,1000",
                   "--force-device-scale-factor=%d" % max(1, dpi // 96),
                   "--default-background-color=FFFFFFFF", url]
        else:
            cmd = [exe, "--headless", "--disable-gpu",
                   "--print-to-pdf=%s" % os.path.abspath(out),
                   "--no-pdf-header-footer", url]
        r = subprocess.run(cmd, capture_output=True, timeout=180)
        if os.path.isfile(out) and os.path.getsize(out) > 0:
            return "chromium(%s)" % os.path.basename(exe), None
        return None, "chromium rc=%d %s" % (
            r.returncode, (r.stderr or b"")[:200])
    except Exception as exc:
        return None, "chromium failed: %s" % exc


def try_matplotlib(svg, out, fmt, dpi, layout_path):
    """Last-resort fallback: simplified re-render from layout.json."""
    if not os.path.isfile(layout_path):
        return None, "layout.json missing; matplotlib fallback needs it"
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.patches import (Ellipse, FancyBboxPatch,
                                        Rectangle)
        import fonts as _fonts
        _fonts.apply_rcparams(cjk=True)
    except Exception as exc:
        return None, "matplotlib unavailable: %s" % exc
    lay = read_json(layout_path, default=None)
    if not lay:
        return None, "layout.json unreadable"
    try:
        cv = lay["canvas"]
        W = cv["width"]
        H = cv.get("height_with_legend") or cv["height"]
        fig, ax = plt.subplots(figsize=(W / 100.0, H / 100.0), dpi=100)
        ax.set_xlim(0, W)
        ax.set_ylim(H, 0)
        ax.axis("off")
        for cid, b in lay["bands"].items():
            if b["kind"] == "membrane":
                ax.plot([20, W - 20], [b["y0"] + 8, b["y0"] + 8],
                        color="#8C6D31", lw=2)
                ax.plot([20, W - 20], [b["y1"] - 8, b["y1"] - 8],
                        color="#8C6D31", lw=2)
            else:
                ax.add_patch(Rectangle(
                    (20, b["y0"]), W - 40, b["y1"] - b["y0"],
                    facecolor="#F4F6F8", edgecolor="#CCCCCC", lw=1))
            if b["label"]:
                ax.text(28, b["y0"] + 16, b["label"], fontsize=9,
                        color="#666666")
        for eid, e in lay["edges"].items():
            ns = lay["nodes"][e["source"]]
            nt = lay["nodes"][e["target"]]
            ls = "--" if e["dash"] else "-"
            ax.annotate("", xy=(nt["x"], nt["y"]), xytext=(ns["x"],
                        ns["y"]),
                        arrowprops=dict(arrowstyle="->", color="#333333",
                                        lw=e["width"], linestyle=ls))
        for nid, n in lay["nodes"].items():
            if n["shape"] == "ellipse":
                ax.add_patch(Ellipse((n["x"], n["y"]), n["w"],
                                     n["h"] + 8, facecolor=n["fill"],
                                     edgecolor="#333333", lw=1.4))
            else:
                ax.add_patch(FancyBboxPatch(
                    (n["x"] - n["w"] / 2, n["y"] - n["h"] / 2),
                    n["w"], n["h"],
                    boxstyle="round,pad=1,rounding_size=6",
                    facecolor=n["fill"], edgecolor="#333333", lw=1.4))
            style = "italic" if n.get("gene_style") else "normal"
            ax.text(n["x"], n["y"] + 4, n["label"], ha="center",
                    fontsize=10, style=style)
        if cv["title"]:
            ax.text(W / 2, 24, cv["title"], ha="center", fontsize=13,
                    weight="bold")
        if fmt == "png":
            fig.savefig(out, dpi=dpi, facecolor="white",
                        bbox_inches="tight")
        else:
            fig.savefig(out, facecolor="white", bbox_inches="tight")
        plt.close(fig)
        return "matplotlib-fallback", None
    except Exception as exc:
        return None, "matplotlib fallback failed: %s" % exc


ROLE_CHIP = {"problem": "#6A3D9A", "method": "#1B7837",
             "result": "#B2182B", "conclusion": "#2166AC"}
ROLE_TEXT = {"problem": "PROBLEM", "method": "METHOD",
             "result": "RESULT", "conclusion": "CONCLUSION"}


def _draw_mech_panel(ax, lay, ox, oy, s):
    """Re-render one mechanism/flow panel from its layout.json."""
    from matplotlib.patches import Ellipse, FancyBboxPatch, Rectangle
    cv = lay["canvas"]
    pw = cv["width"]

    def X(v):
        return ox + v * s

    def Y(v):
        return oy + v * s

    for b in (lay.get("bands") or {}).values():
        h = (b["y1"] - b["y0"]) * s
        if b.get("kind") == "membrane":
            ax.add_patch(Rectangle((X(0), Y(b["y0"])), pw * s, h,
                                   facecolor="#FBF7EF", edgecolor="none"))
            for yy in (b["y0"] + 8, b["y1"] - 8):
                ax.plot([X(8), X(pw - 8)], [Y(yy), Y(yy)],
                        color="#8C6D31", lw=max(0.8, 2 * s))
        else:
            ax.add_patch(Rectangle((X(0), Y(b["y0"])), pw * s, h,
                                   facecolor="#F4F6F8",
                                   edgecolor="#DDDDDD", lw=0.8))
        if b.get("label"):
            ax.text(X(10), Y(b["y0"] + 14), b["label"],
                    fontsize=max(6, 9 * s), color="#666666")
    for e in (lay.get("edges") or {}).values():
        p0, p1 = e["p0"], e["p1"]
        ls = "--" if e.get("dash") else "-"
        col = "#333333"
        if e.get("type") == "inhibition":
            ax.plot([X(p0[0]), X(p1[0])], [Y(p0[1]), Y(p1[1])],
                    color=col, lw=max(0.8, e["width"] * s), ls=ls)
            ax.plot([X(p1[0])], [Y(p1[1])], marker="|",
                    ms=max(4, 9 * s), mew=max(1, 2 * s), color=col)
        else:
            ax.annotate("", xy=(X(p1[0]), Y(p1[1])),
                        xytext=(X(p0[0]), Y(p0[1])),
                        arrowprops=dict(arrowstyle="->", color=col,
                                        lw=max(0.8, e["width"] * s),
                                        linestyle=ls))
    for n in (lay.get("nodes") or {}).values():
        w, h = n["w"] * s, (n["h"] + 8) * s
        fc = n.get("fill") or "#FFFFFF"
        if n["shape"] == "ellipse":
            ax.add_patch(Ellipse((X(n["x"]), Y(n["y"])), w, h,
                                 facecolor=fc, edgecolor="#333333",
                                 lw=1.0))
        else:
            ls = "--" if n["shape"] == "dashed-rrect" else "-"
            ax.add_patch(FancyBboxPatch(
                (X(n["x"]) - w / 2, Y(n["y"]) - h / 2), w, h,
                boxstyle="round,pad=0.02,rounding_size=6",
                facecolor=fc, edgecolor="#333333", lw=1.0,
                linestyle=ls))
        ax.text(X(n["x"]), Y(n["y"]), n["label"], ha="center",
                va="center", fontsize=max(5.5, 10 * s),
                style="italic" if n.get("gene_style") else "normal")


def _draw_chart_panel(ax, cd, ox, oy, s, pw, ph):
    """Redraw one chart from chart_data.json (source-bound values)."""
    from matplotlib.patches import Rectangle
    cats = cd.get("categories") or []
    series = cd.get("series") or []
    dom = cd.get("y_domain") or [0.0, 1.0]
    lo, hi = float(dom[0]), float(dom[1] or 1.0) or 1.0
    x0, x1 = ox + 62 * s, ox + (pw - 18) * s
    y0, y1 = oy + (ph - 48) * s, oy + 22 * s

    def Y(v):
        return y0 - (float(v) - lo) / (hi - lo) * (y0 - y1)

    ax.plot([x0, x1], [y0, y0], color="#333333", lw=1.0)
    ax.plot([x0, x0], [y1, y0], color="#333333", lw=1.0)
    for t in range(6):
        v = lo + (hi - lo) * t / 5.0
        ax.text(x0 - 4 * s, Y(v), "%g" % v, ha="right", va="center",
                fontsize=max(5, 8 * s))
    if not cats:
        return
    slot = (x1 - x0) / len(cats)
    for i, c in enumerate(cats):
        ax.text(x0 + slot * (i + 0.5), y0 + 12 * s, str(c),
                ha="center", fontsize=max(5, 8 * s))
    nb = max(1, len(series))
    for si, sr in enumerate(series):
        vals = sr.get("values") or []
        col = sr.get("color") or "#2166AC"
        if cd.get("chart_type") == "bar":
            bw = slot * 0.55 / nb
            for i, v in enumerate(vals):
                bx = x0 + slot * (i + 0.5) - slot * 0.55 / 2 \
                    + si * bw
                ax.add_patch(Rectangle((bx, Y(v)), bw, y0 - Y(v),
                                       facecolor=col, edgecolor="none"))
                ax.text(bx + bw / 2, Y(v) - 8 * s, str(v), ha="center",
                        fontsize=max(5, 8 * s))
        else:
            xs = [x0 + slot * (i + 0.5) for i in range(len(vals))]
            ax.plot(xs, [Y(v) for v in vals], color=col,
                    lw=max(1, 2 * s), marker="o", ms=max(2, 5 * s))
            for x, v in zip(xs, vals):
                ax.text(x, Y(v) - 10 * s, str(v), ha="center",
                        fontsize=max(5, 8 * s))
    if cd.get("y_label"):
        lab = cd["y_label"] + (" (%s)" % cd["unit"]
                               if cd.get("unit") else "")
        ax.text(ox + 14 * s, (y0 + y1) / 2, lab, rotation=90,
                ha="center", va="center", fontsize=max(5, 8.5 * s))
    if cd.get("x_label"):
        ax.text((x0 + x1) / 2, y0 + 30 * s, cd["x_label"], ha="center",
                fontsize=max(5, 8.5 * s))


def _draw_text_panel(ax, ps, ox, oy, s):
    y = oy + 28 * s
    for b in (ps.get("bullets") or []):
        txt = b.get("text") if isinstance(b, dict) else str(b)
        ax.text(ox + 14 * s, y, u"\u2022 " + (txt or ""),
                fontsize=max(6, 10 * s), va="top")
        y += 30 * s


def try_matplotlib_master(svg, out, fmt, dpi):
    """Fallback preview of the MASTER page from layout_ga.json plus
    per-panel artifacts (mechanism layout.json / chart_data.json /
    panel spec). Simplified vs the SVG render; recorded as a fallback
    so it can never be mistaken for one."""
    svg_dir = os.path.dirname(os.path.abspath(svg))
    lg_path = os.path.join(svg_dir, "layout_ga.json")
    if not os.path.isfile(lg_path):
        return None, "layout_ga.json missing; master fallback needs it"
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.patches import (Ellipse, FancyBboxPatch,
                                        Rectangle)
        import fonts as _fonts
        _fonts.apply_rcparams(cjk=True)
    except Exception as exc:
        return None, "matplotlib unavailable: %s" % exc
    lg = read_json(lg_path, default=None)
    if not lg or not lg.get("cells"):
        return None, "layout_ga.json unreadable or has no cells"
    try:
        cv = lg["canvas"]
        W, H = float(cv["width"]), float(cv["height"])
        fig, ax = plt.subplots(figsize=(W / 100.0, H / 100.0), dpi=100)
        ax.set_xlim(0, W)
        ax.set_ylim(H, 0)
        ax.axis("off")
        ax.add_patch(Rectangle((0, 0), W, H, facecolor="#FFFFFF",
                               edgecolor="none"))
        if cv.get("title"):
            ax.text(W / 2, 30, cv["title"], ha="center", va="center",
                    fontsize=13, weight="bold")
        for cell in lg["cells"]:
            s = float(cell.get("scale") or 1.0)
            ox, oy = float(cell["ox"]), float(cell["oy"])
            pw, ph = float(cell.get("pw") or 0), float(cell.get("ph") or 0)
            role = cell.get("role") or ""
            ax.add_patch(Rectangle((cell["x"], cell["y"]), cell["w"],
                                   cell["h"], facecolor="none",
                                   edgecolor="#DDDDDD", lw=1.0))
            chip = ROLE_TEXT.get(role, (role or "panel").upper())
            chip_w = max(64, int(7.8 * len(chip)) + 14)
            ax.add_patch(FancyBboxPatch(
                (cell["x"] + 8, cell["y"] + 4), chip_w, 16,
                boxstyle="round,pad=0.02,rounding_size=8",
                facecolor=ROLE_CHIP.get(role, "#555555"),
                edgecolor="none"))
            ax.text(cell["x"] + 14, cell["y"] + 12, chip, fontsize=6.8,
                    color="#FFFFFF", weight="bold", va="center")
            if cell.get("title"):
                ax.text(cell["x"] + 12 + chip_w + 8, cell["y"] + 12,
                        cell["title"], fontsize=9.5, weight="bold",
                        va="center", color="#333333")
            d = cell.get("dir") or ""
            kind = cell.get("kind")
            try:
                if kind in ("mechanism", "flow"):
                    pl = read_json(os.path.join(d, "layout.json"),
                                   default=None)
                    if pl:
                        _draw_mech_panel(ax, pl, ox, oy, s)
                elif kind == "chart":
                    cd = read_json(os.path.join(d, "chart_data.json"),
                                   default=None)
                    if cd:
                        _draw_chart_panel(ax, cd, ox, oy, s, pw, ph)
                elif kind == "text":
                    ps = read_json(os.path.join(d, "spec.json"),
                                   default=None) or {}
                    _draw_text_panel(ax, ps, ox, oy, s)
            except Exception as exc:
                ax.text(ox, oy + 12, "[panel %s: %s]"
                        % (cell.get("panel"), str(exc)[:70]),
                        fontsize=7, color="#B2182B")
        sb = lg.get("scale_bar")
        if sb:
            ax.plot([W - 160, W - 40], [H - 14, H - 14],
                    color="#333333", lw=2.5)
            ax.text(W - 100, H - 22, sb, ha="center", fontsize=8)
        if fmt == "png":
            fig.savefig(out, dpi=dpi, facecolor="white")
        else:
            fig.savefig(out, facecolor="white")
        plt.close(fig)
        return "matplotlib-master-fallback", None
    except Exception as exc:
        return None, "matplotlib master fallback failed: %s" % exc


def export(svg, outdir, formats, dpi):
    layout_path = os.path.join(os.path.dirname(os.path.abspath(svg)),
                               "layout.json")
    base = os.path.splitext(os.path.basename(svg))[0]
    versions = {"python": sys.version.split()[0]}
    try:
        import cairosvg  # noqa: F401
        versions["cairosvg"] = getattr(cairosvg, "__version__", "?")
    except Exception:  # noqa: BLE001
        pass
    report = {"ts": now_iso(), "svg": os.path.abspath(svg),
              "versions": versions,
              "requested_formats": formats, "dpi": dpi, "exports": {}}
    for fmt in formats:
        out = os.path.join(outdir, "%s.%s" % (base, fmt))
        attempts = []
        tool = None
        for fn in (try_cairosvg, try_rsvg, try_inkscape, try_chromium):
            tool, err = fn(svg, out, fmt, dpi)
            attempts.append({"tool": fn.__name__.replace("try_", ""),
                             "ok": bool(tool), "error": err})
            if tool:
                break
        if not tool:
            # LibreOffice headless (SVG import) before any re-draw
            # fallback: converts the real SVG rather than an
            # approximation of it
            tool, err = try_soffice(svg, out, fmt, dpi)
            attempts.append({"tool": "soffice",
                             "ok": bool(tool), "error": err})
        if not tool:
            # master page (graphical abstract): layout_ga.json present
            tool, err = try_matplotlib_master(svg, out, fmt, dpi)
            attempts.append({"tool": "matplotlib-master-fallback",
                             "ok": bool(tool), "error": err})
        if not tool:
            tool, err = try_matplotlib(svg, out, fmt, dpi, layout_path)
            attempts.append({"tool": "matplotlib-fallback",
                             "ok": bool(tool), "error": err})
        ok = bool(tool) and os.path.isfile(out) \
            and os.path.getsize(out) > 0
        entry = {"success": ok, "tool": tool, "path": out if ok else None,
                 "attempts": attempts}
        if ok:
            entry["size_bytes"] = os.path.getsize(out)
            if fmt == "png":
                entry["dpi"] = dpi
                import pixels as _pixels
                entry["pixel_inspection"] = _pixels.inspect_png(out)
                eprint("[export] png pixels: %sx%s nonwhite=%s blank=%s"
                       % (entry["pixel_inspection"].get("width"),
                          entry["pixel_inspection"].get("height"),
                          entry["pixel_inspection"]
                          .get("nonwhite_fraction"),
                          entry["pixel_inspection"].get("blank")))
        report["exports"][fmt] = entry
        eprint("[export] %s: %s (%s)" % (fmt, "OK" if ok else "FAILED",
                                         tool or "all tools failed"))
    write_json(os.path.join(outdir, "export_report.json"), report)
    return report


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--svg", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--formats", default="png,pdf")
    ap.add_argument("--dpi", type=int, default=300)
    args = ap.parse_args(argv)
    if not os.path.isfile(args.svg):
        eprint("[export] svg not found: %s" % args.svg)
        return 2
    os.makedirs(args.outdir, exist_ok=True)
    formats = [f.strip() for f in args.formats.split(",") if f.strip()]
    report = export(args.svg, args.outdir, formats, args.dpi)
    failed = [f for f in formats
              if not report["exports"].get(f, {}).get("success")]
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
