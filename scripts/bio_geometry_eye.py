#!/usr/bin/env python3
"""Post-Render Geometry Eye, Multi-Backend Renderer, Source-Preserving Editor & Contract Validator (v3.0).

Non-blocking CLI (always exits 0, reports structured JSON with `passed` / `valid` and actionable coordinates):
  - env-check       : Probe Python packages, CLI renderers, CJK fonts, and container resources
  - render-and-see  : Multi-backend SVG -> PDF/PNG export + SVG curve/box/contrast eye + PyMuPDF PDF eye + PIL PNG eye
  - edit-svg        : Source-preserving in-place SVG DOM patcher (text, attributes, fonts, JSON patch)
  - diff            : Before/after SVG diff with untouched-element geometry preservation ratio
  - validate        : Result JSON + nested output_contract + real output file existence validator
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import warnings
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

sys.dont_write_bytecode = True

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")

URL_REF_RE = re.compile(r"url\(#([^)\s]+)\)")
PATH_TOKEN_RE = re.compile(r"[MmLlHhVvCcQqSsTtAaZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
HEX_COLOR_RE = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")

NAMED_COLORS: Dict[str, Tuple[int, int, int]] = {
    "white": (255, 255, 255),
    "black": (0, 0, 0),
    "red": (255, 0, 0),
    "green": (0, 128, 0),
    "blue": (0, 0, 255),
    "gray": (128, 128, 128),
    "grey": (128, 128, 128),
    "navy": (0, 0, 128),
    "slate": (100, 116, 139),
    "orange": (255, 165, 0),
    "yellow": (255, 255, 0),
}

CONTAINER_KEYWORDS = (
    "bg", "background", "compartment", "canvas", "membrane", "bilayer",
    "nucleus-bg", "panel", "legend", "frame", "border", "backdrop", "zone",
)


def _import_pymupdf():
    try:
        import pymupdf  # type: ignore

        return pymupdf
    except Exception:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                import fitz as pymupdf  # type: ignore

            return pymupdf
        except Exception:
            return None


def probe_module(name: str) -> Dict[str, Any]:
    if name == "pymupdf":
        mod = _import_pymupdf()
        return {"available": mod is not None, "version": getattr(mod, "__version__", None) if mod else None}
    spec = importlib.util.find_spec(name)
    if spec is None:
        return {"available": False, "version": None}
    ver = None
    try:
        mod = __import__(name)
        ver = getattr(mod, "__version__", None)
    except Exception:
        pass
    return {"available": True, "version": ver}


def detect_cjk_fonts() -> List[str]:
    fonts: List[str] = []
    if shutil.which("fc-list"):
        try:
            out = subprocess.check_output(["fc-list", ":lang=zh", "family"], text=True, stderr=subprocess.DEVNULL, timeout=5)
            fonts.extend(sorted({ln.split(",")[0].strip() for ln in out.splitlines() if ln.strip()}))
        except Exception:
            pass
    return fonts[:20]


def cmd_env_check(_: argparse.Namespace) -> int:
    cli_names = (
        "pdftotext", "pdftoppm", "rsvg-convert", "inkscape", "resvg",
        "chromium", "chromium-browser", "google-chrome", "soffice", "libreoffice", "fc-list",
    )
    py_names = ("pymupdf", "pdfplumber", "PIL", "lxml", "cairosvg", "playwright", "matplotlib")
    resources_path = Path("/environment/resources.yaml")
    print(json.dumps({
        "command": "env-check",
        "python_version": sys.version.split()[0],
        "python_libs": {m: probe_module(m) for m in py_names},
        "cli_tools": {t: bool(shutil.which(t)) for t in cli_names},
        "cjk_fonts": detect_cjk_fonts(),
        "resources_yaml_present": resources_path.is_file(),
    }, ensure_ascii=False, indent=2))
    return 0


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _f(val: Optional[str], default: Optional[float] = None) -> Optional[float]:
    if val is None:
        return default
    try:
        return float(re.sub(r"[a-zA-Z%]+$", "", val.strip()))
    except Exception:
        return default


def _parse_color(color: Optional[str]) -> Optional[Tuple[int, int, int]]:
    if not color:
        return None
    c = color.strip().lower()
    if c in ("none", "transparent") or c.startswith("url("):
        return None
    if c in NAMED_COLORS:
        return NAMED_COLORS[c]
    m = HEX_COLOR_RE.match(c)
    if m:
        h = m.group(1)
        if len(h) == 3:
            return (int(h[0] * 2, 16), int(h[1] * 2, 16), int(h[2] * 2, 16))
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    return None


def _contrast_ratio(c1: Tuple[int, int, int], c2: Tuple[int, int, int]) -> float:
    def _lum(rgb: Tuple[int, int, int]) -> float:
        vals = []
        for ch in rgb:
            s = ch / 255.0
            vals.append(s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4)
        return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]

    l1, l2 = _lum(c1), _lum(c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def _parse_viewbox(root: ET.Element) -> Optional[Tuple[float, float, float, float]]:
    vb = root.attrib.get("viewBox")
    if vb:
        nums = [float(x) for x in re.findall(r"[-+]?\d*\.?\d+", vb)]
        if len(nums) == 4 and nums[2] > 0 and nums[3] > 0:
            return (nums[0], nums[1], nums[0] + nums[2], nums[1] + nums[3])
    w, h = _f(root.attrib.get("width")), _f(root.attrib.get("height"))
    if w and h and w > 0 and h > 0:
        return (0.0, 0.0, w, h)
    return None


def _estimate_text_bbox(el: ET.Element) -> Optional[Tuple[float, float, float, float, str, float, str]]:
    txt = " ".join("".join(el.itertext()).split()).strip()
    if not txt:
        return None
    tx = _f(el.attrib.get("x"))
    ty = _f(el.attrib.get("y"))
    if tx is None or ty is None:
        return None
    fs = _f(el.attrib.get("font-size"), 12.0) or 12.0
    tspans = ["".join(t.itertext()).strip() for t in el if _local_tag(t.tag) == "tspan" and "".join(t.itertext()).strip()]
    lines = tspans if tspans else [txt]
    max_w = 0.0
    for ln in lines:
        w = sum(fs * 0.98 if "\u4e00" <= ch <= "\u9fff" else fs * 0.56 for ch in ln)
        max_w = max(max_w, w)
    anchor = el.attrib.get("text-anchor", "start")
    if anchor == "middle":
        x0, x1 = tx - max_w / 2.0, tx + max_w / 2.0
    elif anchor == "end":
        x0, x1 = tx - max_w, tx
    else:
        x0, x1 = tx, tx + max_w
    h = max(fs * 1.15, len(lines) * fs * 1.25)
    fill = el.attrib.get("fill", "#000000")
    return (x0, ty - fs * 0.88, x1, ty - fs * 0.88 + h, txt, fs, fill)


def _sample_cubic(p0: Tuple[float, float], p1: Tuple[float, float], p2: Tuple[float, float], p3: Tuple[float, float], n: int = 16) -> List[Tuple[float, float]]:
    pts: List[Tuple[float, float]] = []
    for i in range(1, n + 1):
        t = i / n
        mt = 1.0 - t
        x = (mt ** 3) * p0[0] + 3 * (mt ** 2) * t * p1[0] + 3 * mt * (t ** 2) * p2[0] + (t ** 3) * p3[0]
        y = (mt ** 3) * p0[1] + 3 * (mt ** 2) * t * p1[1] + 3 * mt * (t ** 2) * p2[1] + (t ** 3) * p3[1]
        pts.append((x, y))
    return pts


def _sample_quad(p0: Tuple[float, float], p1: Tuple[float, float], p2: Tuple[float, float], n: int = 14) -> List[Tuple[float, float]]:
    pts: List[Tuple[float, float]] = []
    for i in range(1, n + 1):
        t = i / n
        mt = 1.0 - t
        x = (mt ** 2) * p0[0] + 2 * mt * t * p1[0] + (t ** 2) * p2[0]
        y = (mt ** 2) * p0[1] + 2 * mt * t * p1[1] + (t ** 2) * p2[1]
        pts.append((x, y))
    return pts


def _sample_line(p0: Tuple[float, float], p1: Tuple[float, float], n: int = 8) -> List[Tuple[float, float]]:
    return [(p0[0] + (p1[0] - p0[0]) * (i / n), p0[1] + (p1[1] - p0[1]) * (i / n)) for i in range(1, n + 1)]


def _sample_svg_path(d: str) -> List[Tuple[float, float]]:
    """Sample points along an SVG path including real cubic/quadratic Bezier curves."""
    tokens = PATH_TOKEN_RE.findall(d or "")
    pts: List[Tuple[float, float]] = []
    i = 0
    cmd = ""
    cx, cy = 0.0, 0.0
    sx, sy = 0.0, 0.0
    last_ctrl: Optional[Tuple[float, float]] = None

    def _next_f() -> float:
        nonlocal i
        v = float(tokens[i])
        i += 1
        return v

    def _has_num() -> bool:
        return i < len(tokens) and not tokens[i].isalpha()

    try:
        while i < len(tokens):
            if tokens[i].isalpha():
                cmd = tokens[i]
                i += 1
            if cmd in ("M", "m"):
                first = True
                while _has_num():
                    x, y = _next_f(), _next_f()
                    if cmd == "m":
                        x, y = cx + x, cy + y
                    if first:
                        cx, cy = x, y
                        sx, sy = x, y
                        pts.append((cx, cy))
                        first = False
                    else:
                        pts.extend(_sample_line((cx, cy), (x, y)))
                        cx, cy = x, y
                last_ctrl = None
            elif cmd in ("L", "l"):
                while _has_num():
                    x, y = _next_f(), _next_f()
                    if cmd == "l":
                        x, y = cx + x, cy + y
                    pts.extend(_sample_line((cx, cy), (x, y)))
                    cx, cy = x, y
                last_ctrl = None
            elif cmd in ("H", "h"):
                while _has_num():
                    x = _next_f()
                    if cmd == "h":
                        x = cx + x
                    pts.extend(_sample_line((cx, cy), (x, cy)))
                    cx = x
                last_ctrl = None
            elif cmd in ("V", "v"):
                while _has_num():
                    y = _next_f()
                    if cmd == "v":
                        y = cy + y
                    pts.extend(_sample_line((cx, cy), (cx, y)))
                    cy = y
                last_ctrl = None
            elif cmd in ("C", "c"):
                while _has_num():
                    x1, y1 = _next_f(), _next_f()
                    x2, y2 = _next_f(), _next_f()
                    x, y = _next_f(), _next_f()
                    if cmd == "c":
                        x1, y1 = cx + x1, cy + y1
                        x2, y2 = cx + x2, cy + y2
                        x, y = cx + x, cy + y
                    pts.extend(_sample_cubic((cx, cy), (x1, y1), (x2, y2), (x, y)))
                    last_ctrl = (x2, y2)
                    cx, cy = x, y
            elif cmd in ("S", "s"):
                while _has_num():
                    x2, y2 = _next_f(), _next_f()
                    x, y = _next_f(), _next_f()
                    if cmd == "s":
                        x2, y2 = cx + x2, cy + y2
                        x, y = cx + x, cy + y
                    x1, y1 = (2 * cx - last_ctrl[0], 2 * cy - last_ctrl[1]) if last_ctrl else (cx, cy)
                    pts.extend(_sample_cubic((cx, cy), (x1, y1), (x2, y2), (x, y)))
                    last_ctrl = (x2, y2)
                    cx, cy = x, y
            elif cmd in ("Q", "q"):
                while _has_num():
                    x1, y1 = _next_f(), _next_f()
                    x, y = _next_f(), _next_f()
                    if cmd == "q":
                        x1, y1 = cx + x1, cy + y1
                        x, y = cx + x, cy + y
                    pts.extend(_sample_quad((cx, cy), (x1, y1), (x, y)))
                    last_ctrl = (x1, y1)
                    cx, cy = x, y
            elif cmd in ("T", "t"):
                while _has_num():
                    x, y = _next_f(), _next_f()
                    if cmd == "t":
                        x, y = cx + x, cy + y
                    x1, y1 = (2 * cx - last_ctrl[0], 2 * cy - last_ctrl[1]) if last_ctrl else (cx, cy)
                    pts.extend(_sample_quad((cx, cy), (x1, y1), (x, y)))
                    last_ctrl = (x1, y1)
                    cx, cy = x, y
            elif cmd in ("A", "a"):
                while _has_num():
                    _rx, _ry, _rot, _laf, _sf = _next_f(), _next_f(), _next_f(), _next_f(), _next_f()
                    x, y = _next_f(), _next_f()
                    if cmd == "a":
                        x, y = cx + x, cy + y
                    pts.extend(_sample_line((cx, cy), (x, y)))
                    cx, cy = x, y
                last_ctrl = None
            elif cmd in ("Z", "z"):
                pts.extend(_sample_line((cx, cy), (sx, sy)))
                cx, cy = sx, sy
                last_ctrl = None
            else:
                i += 1
    except (IndexError, ValueError):
        pass
    return pts


def _interior_points(pts: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
    if len(pts) < 5:
        return pts[1:-1] if len(pts) > 2 else []
    trim = max(2, int(len(pts) * 0.12))
    return pts[trim:-trim] if len(pts) > 2 * trim else pts[1:-1]


def _audit_svg_geometry(svg_path: Path) -> Tuple[Dict[str, Any], List[str], List[str]]:
    issues: List[str] = []
    warnings_list: List[str] = []
    info: Dict[str, Any] = {"exists": svg_path.is_file()}
    if not svg_path.is_file():
        issues.append(f"svg_not_found: {svg_path}")
        return info, issues, warnings_list

    try:
        root = ET.parse(svg_path).getroot()
    except Exception as exc:
        info["xml_valid"] = False
        issues.append(f"svg_parse_error: {exc}")
        return info, issues, warnings_list

    parent_map = {child: parent for parent in root.iter() for child in parent}

    def _in_layer(el: ET.Element, keyword: str) -> bool:
        cur: Optional[ET.Element] = el
        while cur is not None:
            if keyword in cur.attrib.get("id", "").lower():
                return True
            cur = parent_map.get(cur)
        return False

    defined_ids: Set[str] = {el.attrib["id"] for el in root.iter() if "id" in el.attrib}
    defs_ids: Set[str] = set()
    for el in root.iter():
        if _local_tag(el.tag) == "defs":
            for sub in el.iter():
                if "id" in sub.attrib:
                    defs_ids.add(sub.attrib["id"])

    referenced_urls: Set[str] = set()
    for el in root.iter():
        for v in el.attrib.values():
            for m in URL_REF_RE.findall(v):
                referenced_urls.add(m)
    dangling_refs = sorted(referenced_urls - defined_ids)
    if dangling_refs:
        issues.append(f"dangling_marker_or_gradient_refs: {dangling_refs}")

    text_els = [el for el in root.iter() if _local_tag(el.tag) == "text" and not _in_layer(el, "defs")]
    non_empty_texts = [" ".join("".join(el.itertext()).split()).strip() for el in text_els if "".join(el.itertext()).strip()]
    if not non_empty_texts:
        issues.append("editable_text_count_zero")

    italic_genes: List[str] = []
    for el in root.iter():
        if _local_tag(el.tag) in ("text", "tspan") and el.attrib.get("font-style") == "italic":
            t = "".join(el.itertext()).strip()
            if t and t not in italic_genes:
                italic_genes.append(t)

    # Collect non-container node boxes (exclude backgrounds, compartments, legends, dashed complex frames)
    node_boxes: List[Tuple[str, float, float, float, float, str]] = []
    for el in root.iter():
        tag = _local_tag(el.tag)
        if tag not in ("rect", "ellipse", "circle"):
            continue
        if _in_layer(el, "defs") or _in_layer(el, "legend") or _in_layer(el, "compartment") or _in_layer(el, "membrane"):
            continue
        eid = el.attrib.get("id", "")
        if any(kw in eid.lower() for kw in CONTAINER_KEYWORDS):
            continue
        # Skip dashed complex grouping boxes from tight node overlap/overflow checks
        if el.attrib.get("stroke-dasharray") and el.attrib.get("fill", "").lower() in ("none", "transparent", ""):
            continue
        fill = el.attrib.get("fill", "#FFFFFF")
        if tag == "rect":
            x, y = _f(el.attrib.get("x"), 0.0) or 0.0, _f(el.attrib.get("y"), 0.0) or 0.0
            w, h = _f(el.attrib.get("width"), 0.0) or 0.0, _f(el.attrib.get("height"), 0.0) or 0.0
            if 22.0 <= w <= 420.0 and 16.0 <= h <= 180.0:
                node_boxes.append((eid or f"rect_{int(x)}_{int(y)}", x, y, x + w, y + h, fill))
        elif tag == "ellipse":
            cx, cy = _f(el.attrib.get("cx")), _f(el.attrib.get("cy"))
            rx, ry = _f(el.attrib.get("rx")), _f(el.attrib.get("ry"))
            if None not in (cx, cy, rx, ry) and 16.0 <= rx <= 220.0 and 10.0 <= ry <= 120.0:  # type: ignore[operator]
                node_boxes.append((eid or f"ellipse_{int(cx)}_{int(cy)}", cx - rx, cy - ry, cx + rx, cy + ry, fill))  # type: ignore[operator]
        elif tag == "circle":
            cx, cy, r = _f(el.attrib.get("cx")), _f(el.attrib.get("cy")), _f(el.attrib.get("r"))
            if None not in (cx, cy, r) and 14.0 <= r <= 120.0:  # type: ignore[operator]
                node_boxes.append((eid or f"circle_{int(cx)}_{int(cy)}", cx - r, cy - r, cx + r, cy + r, fill))  # type: ignore[operator]

    # Node-vs-node overlap check
    node_overlaps: List[Dict[str, Any]] = []
    for i in range(len(node_boxes)):
        id_a, ax0, ay0, ax1, ay1, _ = node_boxes[i]
        area_a = max(1.0, (ax1 - ax0) * (ay1 - ay0))
        for j in range(i + 1, len(node_boxes)):
            id_b, bx0, by0, bx1, by1, _ = node_boxes[j]
            ix = min(ax1, bx1) - max(ax0, bx0)
            iy = min(ay1, by1) - max(ay0, by0)
            if ix > 6.0 and iy > 6.0:
                area_b = max(1.0, (bx1 - bx0) * (by1 - by0))
                ratio = (ix * iy) / min(area_a, area_b)
                if ratio > 0.12:
                    node_overlaps.append({
                        "a": id_a, "b": id_b,
                        "overlap_w": round(ix, 1), "overlap_h": round(iy, 1), "ratio": round(ratio, 3),
                    })
    if node_overlaps:
        warnings_list.append(f"node_box_overlaps: {len(node_overlaps)}")

    vb = _parse_viewbox(root)
    viewbox_overflows: List[Dict[str, Any]] = []
    if vb:
        vx0, vy0, vx1, vy1 = vb
        for nid, rx0, ry0, rx1, ry1, _ in node_boxes:
            if rx0 < vx0 + 1.0 or ry0 < vy0 + 1.0 or rx1 > vx1 - 1.0 or ry1 > vy1 - 1.0:
                viewbox_overflows.append({"kind": "node", "id": nid, "bbox": [round(rx0, 1), round(ry0, 1), round(rx1, 1), round(ry1, 1)]})

    text_boxes: List[Tuple[float, float, float, float, str]] = []
    box_text_overflows: List[Dict[str, Any]] = []
    low_contrast_texts: List[Dict[str, Any]] = []
    for el in text_els:
        tb = _estimate_text_bbox(el)
        if tb is None:
            continue
        tx0, ty0, tx1, ty1, txt, fs, tfill = tb
        text_boxes.append((tx0, ty0, tx1, ty1, txt))
        if vb:
            vx0, vy0, vx1, vy1 = vb
            if tx0 < vx0 + 1.0 or ty0 < vy0 + 1.0 or tx1 > vx1 - 1.0 or ty1 > vy1 - 1.0:
                viewbox_overflows.append({"kind": "text", "text": txt[:40], "bbox": [round(tx0, 1), round(ty0, 1), round(tx1, 1), round(ty1, 1)]})

        tcx, tcy = (tx0 + tx1) / 2.0, (ty0 + ty1) / 2.0
        for nid, rx0, ry0, rx1, ry1, nfill in node_boxes:
            if rx0 <= tcx <= rx1 and ry0 <= tcy <= ry1:
                est_w = tx1 - tx0
                box_w = rx1 - rx0
                if est_w > box_w - 4.0 and box_w < 360.0:
                    box_text_overflows.append({
                        "node_id": nid,
                        "text": txt[:50],
                        "est_text_w": round(est_w, 1),
                        "box_w": round(box_w, 1),
                        "suggested_min_w": round(est_w + 18.0, 1),
                    })
                fg_rgb = _parse_color(tfill)
                bg_rgb = _parse_color(nfill)
                if fg_rgb and bg_rgb:
                    cr = _contrast_ratio(fg_rgb, bg_rgb)
                    is_bold = el.attrib.get("font-weight", "").lower() in ("bold", "600", "700", "800")
                    min_cr = 3.0 if (fs >= 18.0 or (is_bold and fs >= 14.0)) else 4.5
                    if cr < min_cr:
                        low_contrast_texts.append({
                            "node_id": nid, "text": txt[:40], "contrast_ratio": round(cr, 2),
                            "required": min_cr, "text_fill": tfill, "box_fill": nfill,
                        })
                break

    if box_text_overflows:
        issues.append(f"box_text_overflows: {len(box_text_overflows)}")
    if viewbox_overflows:
        warnings_list.append(f"viewbox_overflows: {len(viewbox_overflows)}")
    if low_contrast_texts:
        warnings_list.append(f"low_contrast_texts: {len(low_contrast_texts)}")

    # True curve-sampled edge-through-text and edge-through-node collision checks
    edge_text_hits: List[Dict[str, Any]] = []
    edge_node_hits: List[Dict[str, Any]] = []
    for el in root.iter():
        tag = _local_tag(el.tag)
        if tag not in ("line", "path", "polyline"):
            continue
        if _in_layer(el, "defs") or _in_layer(el, "legend") or _in_layer(el, "membrane") or _in_layer(el, "compartment"):
            continue
        has_marker = any(k.startswith("marker-") for k in el.attrib)
        eid = el.attrib.get("id", "")
        in_edges = _in_layer(el, "edge")
        if not (has_marker or in_edges or eid.startswith("e") or "edge" in eid.lower() or "arrow" in eid.lower()):
            continue

        pts: List[Tuple[float, float]] = []
        if tag == "line":
            x1, y1 = _f(el.attrib.get("x1")), _f(el.attrib.get("y1"))
            x2, y2 = _f(el.attrib.get("x2")), _f(el.attrib.get("y2"))
            if None not in (x1, y1, x2, y2):
                pts = [(x1, y1)] + _sample_line((x1, y1), (x2, y2), n=12)  # type: ignore[list-item,arg-type]
        elif tag == "polyline":
            nums = [float(n) for n in re.findall(r"[-+]?\d*\.?\d+", el.attrib.get("points", ""))]
            raw = [(nums[k], nums[k + 1]) for k in range(0, len(nums) - 1, 2)]
            if raw:
                pts = [raw[0]]
                for k in range(len(raw) - 1):
                    pts.extend(_sample_line(raw[k], raw[k + 1], n=8))
        else:
            pts = _sample_svg_path(el.attrib.get("d", ""))

        interior = _interior_points(pts)
        if not interior:
            continue

        # Edge vs text
        for tx0, ty0, tx1, ty1, txt in text_boxes:
            if len(txt) <= 2:
                continue
            bx0, by0, bx1, by1 = tx0 + 2.0, ty0 + 2.0, tx1 - 2.0, ty1 - 2.0
            if bx1 <= bx0 or by1 <= by0:
                continue
            if any(bx0 <= px <= bx1 and by0 <= py <= by1 for px, py in interior):
                edge_text_hits.append({"edge_id": eid or tag, "text": txt[:40]})
                break

        # Edge vs non-endpoint node box interior
        start_pt, end_pt = pts[0], pts[-1]
        for nid, rx0, ry0, rx1, ry1, _ in node_boxes:
            # Skip nodes that contain the start or end anchor of this edge (within 14px margin)
            if (rx0 - 14 <= start_pt[0] <= rx1 + 14 and ry0 - 14 <= start_pt[1] <= ry1 + 14) or (
                rx0 - 14 <= end_pt[0] <= rx1 + 14 and ry0 - 14 <= end_pt[1] <= ry1 + 14
            ):
                continue
            ix0, iy0, ix1, iy1 = rx0 + 4.0, ry0 + 4.0, rx1 - 4.0, ry1 - 4.0
            if ix1 <= ix0 or iy1 <= iy0:
                continue
            if any(ix0 <= px <= ix1 and iy0 <= py <= iy1 for px, py in interior):
                edge_node_hits.append({"edge_id": eid or tag, "node_id": nid})
                break

    if edge_text_hits:
        issues.append(f"edge_text_collisions: {len(edge_text_hits)}")
    if edge_node_hits:
        warnings_list.append(f"edge_node_collisions: {len(edge_node_hits)}")

    layer_ids = [el.attrib["id"] for el in root.iter() if _local_tag(el.tag) == "g" and el.attrib.get("id", "").startswith("layer-")]
    edge_count = sum(
        1 for el in root.iter()
        if _local_tag(el.tag) in ("line", "path", "polyline")
        and not _in_layer(el, "defs") and not _in_layer(el, "legend")
        and (any(k.startswith("marker-") for k in el.attrib) or _in_layer(el, "edge"))
    )

    has_legend = any("legend" in el.attrib.get("id", "").lower() for el in root.iter()) or any(
        "legend" in t.lower() or "图例" in t for t in non_empty_texts
    )
    if not has_legend:
        warnings_list.append("no_explicit_legend_group_or_label_detected")

    tbar_present = any("tbar" in mid.lower() or "inhibit" in mid.lower() for mid in defs_ids)
    activate_present = any("arrow" in mid.lower() or "activ" in mid.lower() for mid in defs_ids)

    info.update({
        "xml_valid": True,
        "viewBox": root.attrib.get("viewBox"),
        "layer_ids": layer_ids,
        "node_box_count": len(node_boxes),
        "edge_count": edge_count,
        "editable_text_count": len(non_empty_texts),
        "italic_gene_count": len(italic_genes),
        "italic_genes": italic_genes[:15],
        "dangling_refs": dangling_refs,
        "tbar_markers_present": tbar_present,
        "activate_markers_present": activate_present,
        "has_legend": has_legend,
        "box_text_overflows": box_text_overflows[:12],
        "node_box_overlaps": node_overlaps[:12],
        "viewbox_overflows": viewbox_overflows[:12],
        "edge_text_collisions": edge_text_hits[:12],
        "edge_node_collisions": edge_node_hits[:12],
        "low_contrast_texts": low_contrast_texts[:12],
    })
    return info, issues, warnings_list


def _is_valid_png(p: Path) -> bool:
    try:
        return p.is_file() and p.stat().st_size > 128 and p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    except Exception:
        return False


def _is_valid_pdf(p: Path) -> bool:
    try:
        return p.is_file() and p.stat().st_size > 256 and p.read_bytes()[:5] == b"%PDF-"
    except Exception:
        return False


def _render_cascade(svg_path: Path, pdf_out: Path, png_out: Path) -> List[str]:
    """7-level real rendering cascade: rsvg-convert -> inkscape -> resvg -> cairosvg -> playwright -> chromium -> libreoffice -> pymupdf."""
    used: List[str] = []

    def _done() -> bool:
        return _is_valid_pdf(pdf_out) and _is_valid_png(png_out)

    # 1. rsvg-convert
    if not _done() and shutil.which("rsvg-convert"):
        try:
            if not _is_valid_pdf(pdf_out):
                subprocess.run(["rsvg-convert", "-f", "pdf", "-o", str(pdf_out), str(svg_path)], check=True, capture_output=True, timeout=30)
            if not _is_valid_png(png_out):
                subprocess.run(["rsvg-convert", "-d", "200", "-p", "200", "-f", "png", "-o", str(png_out), str(svg_path)], check=True, capture_output=True, timeout=30)
            if _is_valid_pdf(pdf_out) or _is_valid_png(png_out):
                used.append("rsvg-convert")
        except Exception:
            pass

    # 2. inkscape
    if not _done() and shutil.which("inkscape"):
        try:
            if not _is_valid_pdf(pdf_out):
                subprocess.run(["inkscape", str(svg_path), f"--export-filename={pdf_out}"], check=True, capture_output=True, timeout=45)
            if not _is_valid_png(png_out):
                subprocess.run(["inkscape", str(svg_path), "--export-dpi=200", f"--export-filename={png_out}"], check=True, capture_output=True, timeout=45)
            if _is_valid_pdf(pdf_out) or _is_valid_png(png_out):
                used.append("inkscape")
        except Exception:
            pass

    # 3. resvg (PNG)
    if not _is_valid_png(png_out) and shutil.which("resvg"):
        try:
            subprocess.run(["resvg", "--dpi", "200", str(svg_path), str(png_out)], check=True, capture_output=True, timeout=30)
            if _is_valid_png(png_out):
                used.append("resvg")
        except Exception:
            pass

    # 4. cairosvg
    if not _done():
        try:
            import cairosvg  # type: ignore

            if not _is_valid_pdf(pdf_out):
                cairosvg.svg2pdf(url=str(svg_path), write_to=str(pdf_out))
            if not _is_valid_png(png_out):
                cairosvg.svg2png(url=str(svg_path), write_to=str(png_out), scale=2.0)
            if _is_valid_pdf(pdf_out) or _is_valid_png(png_out):
                used.append("cairosvg")
        except Exception:
            pass

    # 5. playwright
    if not _done() and importlib.util.find_spec("playwright") is not None:
        try:
            from playwright.sync_api import sync_playwright  # type: ignore

            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                page = browser.new_page(viewport={"width": 1600, "height": 1100}, device_scale_factor=2)
                page.goto(svg_path.resolve().as_uri(), wait_until="load", timeout=15000)
                if not _is_valid_png(png_out):
                    page.locator("svg").first.screenshot(path=str(png_out))
                if not _is_valid_pdf(pdf_out):
                    page.pdf(path=str(pdf_out), print_background=True, prefer_css_page_size=True)
                browser.close()
            if _is_valid_pdf(pdf_out) or _is_valid_png(png_out):
                used.append("playwright")
        except Exception:
            pass

    # 6. headless chromium / google-chrome
    if not _done():
        chrome_bin = shutil.which("chromium") or shutil.which("chromium-browser") or shutil.which("google-chrome")
        if chrome_bin:
            uri = svg_path.resolve().as_uri()
            try:
                if not _is_valid_png(png_out):
                    subprocess.run(
                        [chrome_bin, "--headless", "--disable-gpu", "--no-sandbox", "--window-size=1600,1100", f"--screenshot={png_out}", uri],
                        check=True, capture_output=True, timeout=30,
                    )
                if not _is_valid_pdf(pdf_out):
                    subprocess.run(
                        [chrome_bin, "--headless", "--disable-gpu", "--no-sandbox", f"--print-to-pdf={pdf_out}", uri],
                        check=True, capture_output=True, timeout=30,
                    )
                if _is_valid_pdf(pdf_out) or _is_valid_png(png_out):
                    used.append(Path(chrome_bin).name)
            except Exception:
                pass

    # 7. libreoffice + pdftoppm
    if not _done():
        soffice = shutil.which("soffice") or shutil.which("libreoffice")
        if soffice:
            try:
                with tempfile.TemporaryDirectory() as td:
                    td_p = Path(td)
                    profile_uri = (td_p / "lo_profile").resolve().as_uri()
                    subprocess.run(
                        [soffice, f"-env:UserInstallation={profile_uri}", "--headless", "--convert-to", "pdf", "--outdir", str(td_p), str(svg_path)],
                        check=True, capture_output=True, timeout=45,
                    )
                    gen_pdf = td_p / f"{svg_path.stem}.pdf"
                    if gen_pdf.is_file() and _is_valid_pdf(gen_pdf):
                        if not _is_valid_pdf(pdf_out):
                            shutil.copy2(gen_pdf, pdf_out)
                        if not _is_valid_png(png_out) and shutil.which("pdftoppm"):
                            subprocess.run(
                                ["pdftoppm", "-png", "-r", "200", "-singlefile", str(gen_pdf), str(td_p / "out")],
                                check=True, capture_output=True, timeout=30,
                            )
                            gen_png = td_p / "out.png"
                            if _is_valid_png(gen_png):
                                shutil.copy2(gen_png, png_out)
                if _is_valid_pdf(pdf_out) or _is_valid_png(png_out):
                    used.append("libreoffice")
            except Exception:
                pass

    # 8. PyMuPDF (fitz) direct SVG -> PDF + PNG fallback (pure Python wheel, zero external CLI)
    if not _done():
        pymupdf = _import_pymupdf()
        if pymupdf is not None:
            try:
                doc = pymupdf.open(str(svg_path))
                if not _is_valid_pdf(pdf_out):
                    pdf_bytes = doc.convert_to_pdf()
                    pdf_out.write_bytes(pdf_bytes)
                if not _is_valid_png(png_out):
                    page = doc[0]
                    pix = page.get_pixmap(dpi=150, alpha=False)
                    pix.save(str(png_out))
                doc.close()
                if _is_valid_pdf(pdf_out) or _is_valid_png(png_out):
                    used.append("pymupdf")
            except Exception:
                pass

    return used


def _inspect_pdf_eye(pdf_path: Path) -> Dict[str, Any]:
    pymupdf = _import_pymupdf()
    if pymupdf is None:
        return {"inspected": False, "reason": "pymupdf_not_available"}
    doc = pymupdf.open(str(pdf_path))
    overlaps: List[Dict[str, Any]] = []
    overflows: List[Dict[str, Any]] = []
    for pidx, page in enumerate(doc, start=1):
        pw, ph = float(page.rect.width), float(page.rect.height)
        boxes: List[Tuple[Tuple[float, float, float, float], str]] = []
        for blk in page.get_text("dict").get("blocks", []):
            if blk.get("type") != 0:
                continue
            for ln in blk.get("lines", []):
                txt = re.sub(r"\s+", " ", "".join(sp.get("text", "") for sp in ln.get("spans", [])).strip())
                if len(txt) < 2:
                    continue
                lb = ln.get("bbox")
                if not lb or len(lb) < 4:
                    continue
                b = (float(lb[0]), float(lb[1]), float(lb[2]), float(lb[3]))
                boxes.append((b, txt))
                if b[0] < 1.0 or b[1] < 1.0 or b[2] > pw - 1.0 or b[3] > ph - 1.0:
                    overflows.append({"page": pidx, "bbox": [round(v, 1) for v in b], "text": txt[:45]})
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                ax0, ay0, ax1, ay1 = boxes[i][0]
                bx0, by0, bx1, by1 = boxes[j][0]
                ix = min(ax1, bx1) - max(ax0, bx0)
                iy = min(ay1, by1) - max(ay0, by0)
                if ix > 4.0 and iy > 2.5:
                    ratio = (ix * iy) / min(max(1.0, (ax1 - ax0) * (ay1 - ay0)), max(1.0, (bx1 - bx0) * (by1 - by0)))
                    if ratio > 0.08:
                        overlaps.append({"page": pidx, "ratio": round(ratio, 3), "a": boxes[i][1][:40], "b": boxes[j][1][:40]})
    doc.close()
    return {"inspected": True, "pdf_text_overlaps": overlaps[:12], "pdf_boundary_overflows": overflows[:12]}


def _inspect_png_eye(png_path: Path) -> Dict[str, Any]:
    try:
        from PIL import Image, ImageStat  # type: ignore

        with Image.open(png_path) as im:
            rgb = im.convert("RGB")
            w, h = rgb.size
            stat = ImageStat.Stat(rgb)
            mean_std = sum(stat.stddev) / 3.0
            px = rgb.load()
            # Estimate canvas corner background color so light-tinted canvases do not false-positive
            corners = [px[min(2, w - 1), min(2, h - 1)], px[max(0, w - 3), min(2, h - 1)], px[min(2, w - 1), max(0, h - 3)], px[max(0, w - 3), max(0, h - 3)]]
            bg_rgb = tuple(sorted(c[ch] for c in corners)[1] for ch in range(3))

            border_ink = 0
            border_total = 0
            for x in range(0, w, max(1, w // 200)):
                for y in (0, h - 1):
                    r, g, b = px[x, y]
                    border_total += 1
                    if max(abs(r - bg_rgb[0]), abs(g - bg_rgb[1]), abs(b - bg_rgb[2])) > 35:
                        border_ink += 1
            for y in range(0, h, max(1, h // 200)):
                for x in (0, w - 1):
                    r, g, b = px[x, y]
                    border_total += 1
                    if max(abs(r - bg_rgb[0]), abs(g - bg_rgb[1]), abs(b - bg_rgb[2])) > 35:
                        border_ink += 1
            clip_ratio = border_ink / max(1, border_total)
            return {
                "inspected": True,
                "width_px": w,
                "height_px": h,
                "corner_bg_rgb": list(bg_rgb),
                "mean_rgb_std": round(mean_std, 3),
                "is_blank": mean_std < 1.5,
                "border_clip_ratio": round(clip_ratio, 3),
                "edge_clipped": clip_ratio > 0.03,
            }
    except Exception as exc:
        return {"inspected": False, "error": str(exc)}


def cmd_render_and_see(args: argparse.Namespace) -> int:
    svg_path = Path(args.svg)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = svg_path.stem

    svg_info, issues, warnings_list = _audit_svg_geometry(svg_path)

    pdf_out = Path(args.pdf) if args.pdf else (out_dir / f"{stem}.pdf")
    png_out = Path(args.png) if args.png else (out_dir / f"{stem}.png")
    renderers_used: List[str] = []

    if svg_path.is_file() and not args.pdf and not args.png:
        renderers_used = _render_cascade(svg_path, pdf_out, png_out)
        if not renderers_used:
            warnings_list.append("no_local_svg_rasterizer_available_do_not_fabricate_png_or_pdf")
        elif renderers_used == ["pymupdf"]:
            warnings_list.append("pymupdf_fallback_used_avoid_svg_linearGradient_for_full_fidelity")

    pdf_eye = _inspect_pdf_eye(pdf_out) if _is_valid_pdf(pdf_out) else None
    if pdf_eye and pdf_eye.get("pdf_text_overlaps"):
        issues.append(f"pdf_text_overlaps: {len(pdf_eye['pdf_text_overlaps'])}")
    if pdf_eye and pdf_eye.get("pdf_boundary_overflows"):
        issues.append(f"pdf_boundary_overflows: {len(pdf_eye['pdf_boundary_overflows'])}")

    png_eye = _inspect_png_eye(png_out) if _is_valid_png(png_out) else None
    if png_eye and png_eye.get("is_blank"):
        issues.append("png_appears_blank_or_uniform")
    if png_eye and png_eye.get("edge_clipped"):
        issues.append(f"png_edge_clipped: border_clip_ratio={png_eye.get('border_clip_ratio')}")

    print(json.dumps({
        "command": "render-and-see",
        "renderers_used": renderers_used,
        "outputs": {
            "svg": str(svg_path) if svg_path.is_file() else None,
            "pdf": str(pdf_out) if _is_valid_pdf(pdf_out) else None,
            "png": str(png_out) if _is_valid_png(png_out) else None,
        },
        "svg_geometry_eye": svg_info,
        "pdf_geometry_eye": pdf_eye,
        "png_pixel_eye": png_eye,
        "warnings": warnings_list,
        "issues": issues,
        "passed": len(issues) == 0,
    }, ensure_ascii=False, indent=2))
    return 0


def cmd_edit_svg(args: argparse.Namespace) -> int:
    src = Path(args.input)
    dst = Path(args.output)
    if not src.is_file():
        print(json.dumps({"command": "edit-svg", "error": f"input_not_found: {src}", "passed": False}, ensure_ascii=False, indent=2))
        return 0

    tree = ET.parse(src)
    root = tree.getroot()
    changes: List[Dict[str, Any]] = []

    replace_pairs: List[Tuple[str, str]] = []
    for item in args.replace_text or []:
        if "=" in item:
            old, new = item.split("=", 1)
            replace_pairs.append((old, new))

    attr_ops: List[Tuple[str, str, str]] = []
    for item in args.set_attr or []:
        if ":" in item and "=" in item:
            eid, rest = item.split(":", 1)
            attr, val = rest.split("=", 1)
            attr_ops.append((eid.strip(), attr.strip(), val.strip()))

    if args.patch_json:
        pfile = Path(args.patch_json)
        if pfile.is_file():
            patch = json.loads(pfile.read_text(encoding="utf-8"))
            for p in patch.get("replace_text", []):
                replace_pairs.append((str(p["old"]), str(p["new"])))
            for p in patch.get("set_attr", []):
                attr_ops.append((str(p["id"]), str(p["attr"]), str(p["value"])))

    for old, new in replace_pairs:
        for el in root.iter():
            if _local_tag(el.tag) in ("text", "tspan"):
                if el.text and old in el.text:
                    before = el.text
                    el.text = el.text.replace(old, new)
                    changes.append({"op": "replace_text", "id": el.attrib.get("id", ""), "before": before, "after": el.text})

    id_map = {el.attrib["id"]: el for el in root.iter() if "id" in el.attrib}
    for eid, attr, val in attr_ops:
        el = id_map.get(eid)
        if el is not None:
            before = el.attrib.get(attr)
            el.attrib[attr] = val
            changes.append({"op": "set_attr", "id": eid, "attr": attr, "before": before, "after": val})

    dst.parent.mkdir(parents=True, exist_ok=True)
    tree.write(dst, encoding="utf-8", xml_declaration=True)

    diff_summary = _compute_diff(src, dst)
    result = {
        "command": "edit-svg",
        "input": str(src),
        "output": str(dst),
        "change_count": len(changes),
        "change_records": changes,
        "diff_summary": diff_summary,
        "passed": len(changes) > 0,
    }
    if args.diff_out:
        Path(args.diff_out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def _geom_signature(el: ET.Element) -> Tuple[Tuple[str, str], ...]:
    keys = ("x", "y", "width", "height", "cx", "cy", "rx", "ry", "r", "x1", "y1", "x2", "y2", "d", "transform", "fill", "stroke", "marker-end", "marker-start")
    return tuple((k, el.attrib[k]) for k in keys if k in el.attrib)


def _compute_diff(b_path: Path, a_path: Path) -> Dict[str, Any]:
    b_root = ET.parse(b_path).getroot()
    a_root = ET.parse(a_path).getroot()
    b_map = {el.attrib["id"]: el for el in b_root.iter() if "id" in el.attrib}
    a_map = {el.attrib["id"]: el for el in a_root.iter() if "id" in el.attrib}
    shared = sorted(set(b_map) & set(a_map))
    unchanged_geom = sum(1 for eid in shared if _geom_signature(b_map[eid]) == _geom_signature(a_map[eid]))
    modified_ids = [eid for eid in shared if _geom_signature(b_map[eid]) != _geom_signature(a_map[eid])]
    b_texts = {" ".join("".join(el.itertext()).split()).strip() for el in b_root.iter() if _local_tag(el.tag) == "text"}
    a_texts = {" ".join("".join(el.itertext()).split()).strip() for el in a_root.iter() if _local_tag(el.tag) == "text"}
    return {
        "preserved_ids_count": len(shared),
        "preserved_geometry_ratio": round(unchanged_geom / max(1, len(shared)), 4),
        "modified_ids": modified_ids[:25],
        "added_ids": sorted(set(a_map) - set(b_map))[:20],
        "removed_ids": sorted(set(b_map) - set(a_map))[:20],
        "added_texts": sorted(a_texts - b_texts)[:20],
        "removed_texts": sorted(b_texts - a_texts)[:20],
    }


def cmd_diff(args: argparse.Namespace) -> int:
    b_path, a_path = Path(args.before), Path(args.after)
    if not b_path.is_file() or not a_path.is_file():
        print(json.dumps({"command": "diff", "error": "missing_before_or_after_file"}, ensure_ascii=False, indent=2))
        return 0
    out = {"command": "diff", **_compute_diff(b_path, a_path)}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def extract_contract_keys(contract: Any) -> Tuple[List[str], Dict[str, List[str]]]:
    """Return (top_level_keys, nested_dict_subkeys) from flat or nested output_contract."""
    top: List[str] = []
    nested: Dict[str, List[str]] = {}
    if isinstance(contract, dict):
        if isinstance(contract.get("required_fields"), list):
            top = [str(x) for x in contract["required_fields"]]
        elif isinstance(contract.get("fields"), dict):
            for k, v in contract["fields"].items():
                top.append(str(k))
                if isinstance(v, dict):
                    nested[str(k)] = [str(sk) for sk in v.keys()]
        elif isinstance(contract.get("fields"), list):
            top = [str(x) for x in contract["fields"]]
        else:
            for k, v in contract.items():
                if k in ("description", "notes", "format"):
                    continue
                top.append(str(k))
                if isinstance(v, dict):
                    nested[str(k)] = [str(sk) for sk in v.keys() if sk not in ("description", "notes", "type")]
    elif isinstance(contract, list):
        top = [str(x) for x in contract]
    return top, nested


def _collect_file_refs(obj: Any) -> List[str]:
    refs: List[str] = []
    if isinstance(obj, str) and any(obj.lower().endswith(ext) for ext in (".svg", ".png", ".pdf", ".drawio", ".json", ".tsv", ".md")):
        refs.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            refs.extend(_collect_file_refs(v))
    elif isinstance(obj, list):
        for v in obj:
            refs.extend(_collect_file_refs(v))
    return refs


def cmd_validate(args: argparse.Namespace) -> int:
    issues: List[str] = []
    warnings_list: List[str] = []
    res_p, case_p = Path(args.result), Path(args.case)
    res_obj: Dict[str, Any] = {}
    case_obj: Dict[str, Any] = {}

    if res_p.is_file():
        try:
            res_obj = json.loads(res_p.read_text(encoding="utf-8"))
        except Exception as exc:
            issues.append(f"invalid_result_json: {exc}")
    else:
        issues.append(f"missing_result_json: {res_p}")

    if case_p.is_file():
        try:
            case_obj = json.loads(case_p.read_text(encoding="utf-8"))
        except Exception as exc:
            warnings_list.append(f"invalid_case_json: {exc}")

    if case_obj.get("case_id") and res_obj.get("case_id") != case_obj.get("case_id"):
        issues.append(f"case_id_mismatch: expected={case_obj.get('case_id')} got={res_obj.get('case_id')}")

    req_top, req_nested = extract_contract_keys(case_obj.get("output_contract"))
    missing_keys = [k for k in req_top if k not in res_obj]
    for parent_k, sub_keys in req_nested.items():
        val = res_obj.get(parent_k)
        if isinstance(val, dict):
            for sk in sub_keys:
                if sk not in val:
                    missing_keys.append(f"{parent_k}.{sk}")
    if missing_keys:
        issues.append(f"missing_output_contract_keys: {missing_keys}")

    if res_obj.get("status") not in ("success", "partial", "failed"):
        warnings_list.append("status_should_be_success_partial_or_failed")

    out_dir = Path(args.output_dir) if args.output_dir else res_p.parent
    existing_files = sorted(p.name for p in out_dir.iterdir() if p.is_file()) if out_dir.is_dir() else []

    missing_referenced_files: List[str] = []
    for ref in _collect_file_refs(res_obj):
        cand = Path(ref)
        if not cand.is_absolute():
            cand = out_dir / ref
        if not cand.is_file() or cand.stat().st_size == 0:
            missing_referenced_files.append(ref)
    if missing_referenced_files:
        issues.append(f"missing_or_empty_referenced_files: {missing_referenced_files}")

    print(json.dumps({
        "command": "validate",
        "case_id_ok": not any("case_id_mismatch" in i for i in issues),
        "missing_contract_keys": missing_keys,
        "missing_referenced_files": missing_referenced_files,
        "output_dir_files": existing_files,
        "warnings": warnings_list,
        "issues": issues,
        "valid": len(issues) == 0,
    }, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Post-Render Geometry Eye & Source-Preserving SVG Toolkit (v3.0)")
    sub = p.add_subparsers(dest="subcmd", required=True)

    sub.add_parser("env-check").set_defaults(func=cmd_env_check)

    rs = sub.add_parser("render-and-see")
    rs.add_argument("--svg", required=True)
    rs.add_argument("--out-dir", required=True)
    rs.add_argument("--pdf", default=None)
    rs.add_argument("--png", default=None)
    rs.set_defaults(func=cmd_render_and_see)

    ed = sub.add_parser("edit-svg")
    ed.add_argument("--input", required=True)
    ed.add_argument("--output", required=True)
    ed.add_argument("--replace-text", action="append", default=[])
    ed.add_argument("--set-attr", action="append", default=[])
    ed.add_argument("--patch-json", default=None)
    ed.add_argument("--diff-out", default=None)
    ed.set_defaults(func=cmd_edit_svg)

    df = sub.add_parser("diff")
    df.add_argument("--before", required=True)
    df.add_argument("--after", required=True)
    df.set_defaults(func=cmd_diff)

    va = sub.add_parser("validate")
    va.add_argument("--result", required=True)
    va.add_argument("--case", required=True)
    va.add_argument("--output-dir", default=None)
    va.set_defaults(func=cmd_validate)
    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
