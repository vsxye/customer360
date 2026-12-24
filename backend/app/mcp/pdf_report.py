"""Pure-Python offline PDF 1.4 report generator with native vector charts (zero external deps)."""

from __future__ import annotations

import math
import textwrap
from datetime import datetime, timezone
from typing import Any

# Rumango executive palette (RGB 0..1)
_PALETTE = [
    (0.93, 0.39, 0.13),  # orange
    (0.11, 0.25, 0.45),  # navy blue
    (0.06, 0.62, 0.45),  # emerald
    (0.39, 0.36, 0.85),  # indigo
    (0.84, 0.62, 0.14),  # amber gold
    (0.45, 0.51, 0.60),  # slate
]


def _pdf_escape(text: str) -> str:
    safe = (
        str(text or "")
        .replace("\u2014", "-")
        .replace("\u2013", "-")
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u00b7", "|")
        .replace("\u2022", "-")
        .replace("\u2192", "->")
        .replace("\u00a0", " ")
    )
    ascii_only = safe.encode("latin-1", "replace").decode("latin-1")
    return ascii_only.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _fmt_num(val: float) -> str:
    av = abs(val)
    if av >= 1_000_000_000:
        return f"{val / 1_000_000_000:.2f}B"
    if av >= 1_000_000:
        return f"{val / 1_000_000:.2f}M"
    if av >= 1_000:
        return f"{val / 1_000:.1f}K"
    if float(val).is_integer():
        return f"{int(val)}"
    return f"{val:.2f}"


def _rgb(color: tuple[float, float, float]) -> str:
    return f"{color[0]:.3f} {color[1]:.3f} {color[2]:.3f}"


def _arc_bezier_segment(cx: float, cy: float, r: float, a0: float, a1: float) -> str:
    """Approximate a circular arc [a0, a1] (<=90 deg) with a single cubic Bezier curve."""
    alpha = math.tan((a1 - a0) / 4.0) * (4.0 / 3.0)
    x0, y0 = cx + r * math.cos(a0), cy + r * math.sin(a0)
    x3, y3 = cx + r * math.cos(a1), cy + r * math.sin(a1)
    x1, y1 = x0 - alpha * r * math.sin(a0), y0 + alpha * r * math.cos(a0)
    x2, y2 = x3 + alpha * r * math.sin(a1), y3 - alpha * r * math.cos(a1)
    return f"{x1:.2f} {y1:.2f} {x2:.2f} {y2:.2f} {x3:.2f} {y3:.2f} c"


def _donut_slice_cmds(
    cx: float, cy: float, r_outer: float, r_inner: float, a_start: float, a_end: float, color: tuple[float, float, float]
) -> list[str]:
    cmds = [f"{_rgb(color)} rg"]
    span = a_end - a_start
    if span <= 0.001:
        return []
    steps = max(1, int(math.ceil(span / (math.pi / 2.2))))
    da = span / steps
    # Outer arc CCW
    x0, y0 = cx + r_outer * math.cos(a_start), cy + r_outer * math.sin(a_start)
    cmds.append(f"{x0:.2f} {y0:.2f} m")
    for s in range(steps):
        cmds.append(_arc_bezier_segment(cx, cy, r_outer, a_start + s * da, a_start + (s + 1) * da))
    # Inner arc CW back
    xi, yi = cx + r_inner * math.cos(a_end), cy + r_inner * math.sin(a_end)
    cmds.append(f"{xi:.2f} {yi:.2f} l")
    for s in range(steps):
        cmds.append(_arc_bezier_segment(cx, cy, r_inner, a_end - s * da, a_end - (s + 1) * da))
    cmds.append("h f")
    return cmds


def _circle_cmds(cx: float, cy: float, r: float, color: tuple[float, float, float]) -> list[str]:
    k = 0.55228475 * r
    return [
        f"{_rgb(color)} rg",
        f"{cx + r:.2f} {cy:.2f} m",
        f"{cx + r:.2f} {cy + k:.2f} {cx + k:.2f} {cy + r:.2f} {cx:.2f} {cy + r:.2f} c",
        f"{cx - k:.2f} {cy + r:.2f} {cx - r:.2f} {cy + k:.2f} {cx - r:.2f} {cy:.2f} c",
        f"{cx - r:.2f} {cy - k:.2f} {cx - k:.2f} {cy - r:.2f} {cx:.2f} {cy - r:.2f} c",
        f"{cx + k:.2f} {cy - r:.2f} {cx + r:.2f} {cy - k:.2f} {cx + r:.2f} {cy:.2f} c",
        "f",
    ]


def _draw_chart(cmds: list[str], chart: dict[str, Any], x: float, top_y: float, w: float, h: float) -> None:
    """Render a crisp pure-vector chart card (bar, horizontal-bar, line, donut)."""
    ctype = str(chart.get("chart_type") or "bar").lower()
    labels = [str(lb) for lb in (chart.get("labels") or [])][:14]
    series = [s for s in (chart.get("series") or []) if isinstance(s, dict) and s.get("data")][:3]
    if not labels or not series:
        return

    bot_y = top_y - h
    # Subtle chart frame background
    cmds.append(f"0.98 0.985 0.992 rg {x:.1f} {bot_y:.1f} {w:.1f} {h:.1f} re f")
    cmds.append(f"0.87 0.90 0.94 RG 0.6 w {x:.1f} {bot_y:.1f} {w:.1f} {h:.1f} re S")

    # Small chart caption / legend top row
    ctitle = str(chart.get("title") or "").strip()
    if ctitle:
        cmds.append("0.18 0.22 0.28 rg")
        cmds.append(f"BT /F2 8.2 Tf {x + 10:.1f} {top_y - 13:.1f} Td ({_pdf_escape(ctitle[:48])}) Tj ET")
    if len(series) > 1:
        lx = x + w - 10
        for si in range(len(series) - 1, -1, -1):
            sname = str(series[si].get("name") or f"Series {si + 1}")[:18]
            sw = len(sname) * 4.3 + 16
            lx -= sw
            col = _PALETTE[si % len(_PALETTE)]
            cmds.append(f"{_rgb(col)} rg {lx:.1f} {top_y - 13:.1f} 6 6 re f")
            cmds.append("0.28 0.33 0.40 rg")
            cmds.append(f"BT /F1 6.8 Tf {lx + 9:.1f} {top_y - 12.5:.1f} Td ({_pdf_escape(sname)}) Tj ET")

    plot_top = top_y - 26
    plot_bot = bot_y + 24

    if ctype == "donut":
        raw_vals = [max(0.0, float(v or 0.0)) for v in (series[0].get("data") or [])[:len(labels)]]
        total = sum(raw_vals)
        if total <= 0:
            return
        cx = x + min(115, w * 0.28)
        cy = (plot_top + plot_bot) / 2.0 + 2
        r_out = min(56.0, (plot_top - plot_bot) * 0.45)
        r_in = r_out * 0.56
        angle = math.pi / 2.0
        for idx, val in enumerate(raw_vals):
            if val <= 0:
                continue
            sweep = (val / total) * 2.0 * math.pi
            cmds.extend(_donut_slice_cmds(cx, cy, r_out, r_in, angle - sweep, angle, _PALETTE[idx % len(_PALETTE)]))
            angle -= sweep
        # Center total label
        cmds.append("0.10 0.14 0.20 rg")
        tot_lbl = _fmt_num(total)
        cmds.append(f"BT /F2 9.5 Tf {cx - len(tot_lbl) * 2.6:.1f} {cy - 3:.1f} Td ({_pdf_escape(tot_lbl)}) Tj ET")
        # Legend on right
        leg_x = cx + r_out + 28
        leg_y = plot_top - 10
        for idx, (lbl, val) in enumerate(zip(labels[:8], raw_vals[:8])):
            pct = (val / total) * 100.0
            col = _PALETTE[idx % len(_PALETTE)]
            cmds.append(f"{_rgb(col)} rg {leg_x:.1f} {leg_y - 2:.1f} 8 8 re f")
            cmds.append("0.15 0.19 0.25 rg")
            row_txt = f"{lbl[:26]}  -  {_fmt_num(val)} ({pct:.1f}%)"
            cmds.append(f"BT /F1 7.6 Tf {leg_x + 12:.1f} {leg_y:.1f} Td ({_pdf_escape(row_txt)}) Tj ET")
            leg_y -= 14.5
        return

    all_vals = [float(v) for s in series for v in (s.get("data") or [])[:len(labels)] if v is not None]
    if not all_vals:
        return
    max_v = max(all_vals)
    min_v = min(0.0, min(all_vals))
    span = max(max_v - min_v, 1e-6)

    if ctype == "horizontal-bar":
        items = list(zip(labels, [float(v or 0.0) for v in (series[0].get("data") or [])[:len(labels)]]))[:8]
        n = max(1, len(items))
        lbl_w = 128.0
        bx0 = x + lbl_w
        bw_max = max(60.0, w - lbl_w - 58.0)
        row_h = (plot_top - (bot_y + 10)) / n
        bar_h = min(14.0, row_h * 0.62)
        for idx, (lbl, val) in enumerate(items):
            yc = plot_top - idx * row_h - row_h / 2.0
            cmds.append("0.22 0.27 0.34 rg")
            cmds.append(f"BT /F1 7.2 Tf {x + 10:.1f} {yc - 2.5:.1f} Td ({_pdf_escape(lbl[:24])}) Tj ET")
            frac = max(0.0, (val - min_v) / span)
            blen = max(1.5, frac * bw_max)
            col = _PALETTE[idx % len(_PALETTE)] if len(items) <= 5 else _PALETTE[0]
            cmds.append(f"{_rgb(col)} rg {bx0:.1f} {yc - bar_h / 2.0:.1f} {blen:.1f} {bar_h:.1f} re f")
            cmds.append("0.12 0.16 0.22 rg")
            cmds.append(f"BT /F2 6.9 Tf {bx0 + blen + 4:.1f} {yc - 2.4:.1f} Td ({_pdf_escape(_fmt_num(val))}) Tj ET")
        return

    # Shared Cartesian frame for vertical bar & line charts
    px0 = x + 46.0
    px1 = x + w - 14.0
    pw = max(60.0, px1 - px0)
    ph = max(40.0, plot_top - plot_bot)

    # Horizontal gridlines + Y labels
    for gi in range(5):
        gy = plot_bot + (gi / 4.0) * ph
        gv = min_v + (gi / 4.0) * span
        cmds.append(f"0.87 0.89 0.93 RG 0.45 w {px0:.1f} {gy:.1f} m {px1:.1f} {gy:.1f} l S")
        cmds.append("0.42 0.46 0.54 rg")
        gl = _fmt_num(gv)
        cmds.append(f"BT /F1 6.5 Tf {px0 - max(22, len(gl) * 3.8 + 4):.1f} {gy - 2:.1f} Td ({_pdf_escape(gl)}) Tj ET")

    # Baseline axis
    zero_y = plot_bot + ((0.0 - min_v) / span) * ph
    cmds.append(f"0.45 0.50 0.58 RG 0.7 w {px0:.1f} {zero_y:.1f} m {px1:.1f} {zero_y:.1f} l S")

    n_lbl = len(labels)
    if ctype == "line":
        for si, s in enumerate(series):
            vals = [float(v or 0.0) for v in (s.get("data") or [])[:n_lbl]]
            if not vals:
                continue
            col = _PALETTE[si % len(_PALETTE)]
            pts = [
                (px0 + (i / max(1, len(vals) - 1)) * pw, plot_bot + ((v - min_v) / span) * ph)
                for i, v in enumerate(vals)
            ]
            # Soft tint under primary line
            if si == 0 and len(pts) >= 2:
                cmds.append(f"0.98 0.93 0.90 rg {pts[0][0]:.1f} {zero_y:.1f} m")
                for px, py in pts:
                    cmds.append(f"{px:.1f} {py:.1f} l")
                cmds.append(f"{pts[-1][0]:.1f} {zero_y:.1f} l h f")
            cmds.append(f"{_rgb(col)} RG 1.7 w {pts[0][0]:.1f} {pts[0][1]:.1f} m")
            for px, py in pts[1:]:
                cmds.append(f"{px:.1f} {py:.1f} l")
            cmds.append("S")
            for px, py in pts:
                cmds.extend(_circle_cmds(px, py, 2.3, col))
        # X labels (sparse if many)
        step = max(1, int(math.ceil(n_lbl / 7.0)))
        for i in range(0, n_lbl, step):
            lx = px0 + (i / max(1, n_lbl - 1)) * pw
            txt = labels[i][:10]
            cmds.append("0.32 0.37 0.44 rg")
            cmds.append(f"BT /F1 6.3 Tf {max(px0 - 4, lx - len(txt) * 1.8):.1f} {bot_y + 9:.1f} Td ({_pdf_escape(txt)}) Tj ET")
        return

    # Vertical grouped bar chart
    group_w = pw / max(1, n_lbl)
    ns = len(series)
    bar_w = min(28.0, (group_w * 0.72) / max(1, ns))
    for i, lbl in enumerate(labels):
        gx = px0 + i * group_w + (group_w - bar_w * ns) / 2.0
        for si, s in enumerate(series):
            vals = s.get("data") or []
            if i >= len(vals) or vals[i] is None:
                continue
            v = float(vals[i])
            vy = plot_bot + ((v - min_v) / span) * ph
            by0 = min(zero_y, vy)
            bh = max(1.2, abs(vy - zero_y))
            bx = gx + si * bar_w
            col = _PALETTE[si % len(_PALETTE)]
            cmds.append(f"{_rgb(col)} rg {bx:.1f} {by0:.1f} {bar_w - 1.2:.1f} {bh:.1f} re f")
            if n_lbl <= 8 and ns <= 2:
                vt = _fmt_num(v)
                cmds.append("0.18 0.22 0.28 rg")
                cmds.append(f"BT /F1 5.9 Tf {bx:.1f} {max(by0, vy) + 2.5:.1f} Td ({_pdf_escape(vt)}) Tj ET")
        # X axis label
        max_chars = max(5, min(12, int(group_w / 3.9)))
        txt = lbl[:max_chars]
        cmds.append("0.30 0.35 0.42 rg")
        cmds.append(f"BT /F1 6.3 Tf {px0 + i * group_w + 2:.1f} {bot_y + 9:.1f} Td ({_pdf_escape(txt)}) Tj ET")


def build_report_pdf(
    *,
    title: str,
    subtitle: str,
    sections: list[dict[str, Any]],
    footer_note: str = "Source: Live Oracle / Workspace | Generated by Rumango Customer 360 | Authorized human review required.",
) -> bytes:
    """Render a multi-page Letter PDF containing banner, key-value cards, native vector charts, and tables."""
    page_w, page_h = 612, 792
    margin_x = 40
    usable = page_w - 2 * margin_x
    top_y = 740
    bottom_y = 54

    pages_cmds: list[list[str]] = []
    cmds: list[str] = []
    y = top_y

    def start_page(first: bool = False) -> None:
        nonlocal cmds, y
        cmds = []
        pages_cmds.append(cmds)
        if first:
            cmds.append(f"0.07 0.11 0.18 rg 0 {page_h - 86} {page_w} 86 re f")
            cmds.append(f"0.93 0.39 0.13 rg 0 {page_h - 90} {page_w} 4 re f")
            cmds.append("1 1 1 rg")
            cmds.append(f"BT /F2 16.5 Tf {margin_x} {page_h - 37} Td ({_pdf_escape(title[:76])}) Tj ET")
            cmds.append("0.82 0.87 0.94 rg")
            cmds.append(f"BT /F1 9.2 Tf {margin_x} {page_h - 57} Td ({_pdf_escape(subtitle[:108])}) Tj ET")
            stamp = datetime.now(timezone.utc).strftime("Generated %Y-%m-%d %H:%M UTC")
            cmds.append(f"BT /F1 7.8 Tf {margin_x} {page_h - 74} Td ({_pdf_escape(stamp)}) Tj ET")
            y = page_h - 112
        else:
            cmds.append(f"0.93 0.39 0.13 rg 0 {page_h - 6} {page_w} 6 re f")
            cmds.append("0.35 0.40 0.48 rg")
            cmds.append(f"BT /F2 9 Tf {margin_x} {page_h - 26} Td ({_pdf_escape(title[:82])}) Tj ET")
            y = page_h - 48

    def ensure_space(needed: float) -> None:
        if y - needed < bottom_y:
            start_page(first=False)

    start_page(first=True)

    for sec in sections:
        heading = str(sec.get("heading") or "").strip()
        if heading:
            # Keep heading with chart if a chart immediately follows
            ensure_space(185 if sec.get("chart") else 34)
            cmds.append("0.07 0.11 0.18 rg")
            cmds.append(f"BT /F2 11.8 Tf {margin_x} {y} Td ({_pdf_escape(heading[:86])}) Tj ET")
            cmds.append(f"0.86 0.89 0.93 RG 0.7 w {margin_x} {y - 5} m {page_w - margin_x} {y - 5} l S")
            y -= 19

        for raw_line in (sec.get("lines") or []):
            for wrapped in textwrap.wrap(str(raw_line), width=96) or [""]:
                ensure_space(14)
                cmds.append("0.18 0.22 0.28 rg")
                cmds.append(f"BT /F1 9.2 Tf {margin_x} {y} Td ({_pdf_escape(wrapped)}) Tj ET")
                y -= 12.8

        kv_rows = sec.get("kv") or []
        for idx, (k, v) in enumerate(kv_rows):
            ensure_space(16)
            if idx % 2 == 0:
                cmds.append(f"0.95 0.96 0.98 rg {margin_x} {y - 3} {usable} 14 re f")
            cmds.append("0.30 0.35 0.43 rg")
            cmds.append(f"BT /F2 8.6 Tf {margin_x + 6} {y} Td ({_pdf_escape(str(k)[:38])}) Tj ET")
            cmds.append("0.08 0.11 0.16 rg")
            cmds.append(f"BT /F1 8.6 Tf {margin_x + 210} {y} Td ({_pdf_escape(str(v)[:62])}) Tj ET")
            y -= 14.5
        if kv_rows:
            y -= 6

        chart = sec.get("chart")
        if chart and isinstance(chart, dict):
            ch = 160.0
            ensure_space(ch + 12)
            _draw_chart(cmds, chart, margin_x, y, usable, ch)
            y -= (ch + 10)

        table = sec.get("table")
        if table and table.get("headers") and table.get("rows"):
            headers = [str(h) for h in table["headers"]][:7]
            ncols = len(headers)
            col_w = usable / max(1, ncols)
            max_chars = max(8, int(col_w / 5.0))
            ensure_space(28)
            cmds.append(f"0.12 0.17 0.25 rg {margin_x} {y - 4} {usable} 16 re f")
            cmds.append("1 1 1 rg")
            for ci, h in enumerate(headers):
                cmds.append(f"BT /F2 7.9 Tf {margin_x + ci * col_w + 4:.1f} {y} Td ({_pdf_escape(h[:max_chars])}) Tj ET")
            y -= 16
            for ri, row in enumerate(table["rows"][:40]):
                ensure_space(13.5)
                if ri % 2 == 1:
                    cmds.append(f"0.96 0.97 0.99 rg {margin_x} {y - 3} {usable} 13 re f")
                cmds.append("0.15 0.19 0.25 rg")
                for ci in range(ncols):
                    cell = str(row[ci] if ci < len(row) else "")
                    cmds.append(f"BT /F1 7.4 Tf {margin_x + ci * col_w + 4:.1f} {y} Td ({_pdf_escape(cell[:max_chars + 1])}) Tj ET")
                y -= 12.8
            y -= 7

        y -= 8

    total_pages = len(pages_cmds)
    for pi, pcmds in enumerate(pages_cmds, 1):
        pcmds.append(f"0.86 0.89 0.93 RG 0.5 w {margin_x} 38 m {page_w - margin_x} 38 l S")
        pcmds.append("0.42 0.46 0.54 rg")
        pcmds.append(f"BT /F1 7.4 Tf {margin_x} 24 Td ({_pdf_escape(footer_note[:102])}) Tj ET")
        pcmds.append(f"BT /F1 7.4 Tf {page_w - margin_x - 52} 24 Td (Page {pi} of {total_pages}) Tj ET")

    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog_id = add_obj(b"")
    pages_id = add_obj(b"")
    font_reg_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    font_bold_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

    page_ids: list[int] = []
    for pcmds in pages_cmds:
        stream = ("\n".join(pcmds) + "\n").encode("latin-1", "replace")
        content_id = add_obj(f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"endstream")
        pid = add_obj(
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {page_w} {page_h}] "
            f"/Resources << /Font << /F1 {font_reg_id} 0 R /F2 {font_bold_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>".encode("ascii")
        )
        page_ids.append(pid)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")

    buf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for idx, obj in enumerate(objects, 1):
        offsets.append(len(buf))
        buf.extend(f"{idx} 0 obj\n".encode("ascii"))
        buf.extend(obj)
        buf.extend(b"\nendobj\n")

    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(buf)
