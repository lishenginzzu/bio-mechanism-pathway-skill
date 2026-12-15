#!/usr/bin/env python3
"""Unit & integration tests for bio_geometry_eye.py (v3.0)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

SKILL_ROOT = Path(__file__).resolve().parent.parent
CLI = SKILL_ROOT / "scripts" / "bio_geometry_eye.py"


def run_cli(*args: str) -> dict:
    proc = subprocess.run(
        [sys.executable, "-B", str(CLI), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


CLEAN_SVG = """<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 700" width="1200" height="700">
  <defs>
    <marker id="arrow-activate" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto">
      <path d="M 0 1.2 L 9 5 L 0 8.8 z" fill="#0072B2"/>
    </marker>
    <marker id="tbar-inhibit" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="8" orient="auto">
      <line x1="8" y1="0.8" x2="8" y2="9.2" stroke="#D55E00" stroke-width="2.8" stroke-linecap="round"/>
    </marker>
    <marker id="arrow-uncertain" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto">
      <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#64748B"/>
    </marker>
  </defs>
  <g id="layer-compartments">
    <rect id="canvas-bg" x="0" y="0" width="1200" height="700" fill="#FFFFFF"/>
    <rect id="compartment-cyto" x="40" y="160" width="1120" height="320" rx="16" fill="#FFFBEB"/>
  </g>
  <g id="layer-membranes">
    <path id="membrane-outer" d="M 40 160 Q 600 140 1160 160" fill="none" stroke="#CBD5E1" stroke-width="10"/>
  </g>
  <g id="layer-edges">
    <path id="e1" d="M 220 260 L 420 260" fill="none" stroke="#0072B2" stroke-width="2.5" marker-end="url(#arrow-activate)"/>
    <path id="e2" d="M 560 260 C 620 190 740 190 800 260" fill="none" stroke="#D55E00" stroke-width="2.5" marker-end="url(#tbar-inhibit)"/>
    <path id="e3" d="M 880 300 L 880 510" fill="none" stroke="#64748B" stroke-width="2.2" stroke-dasharray="6,4" marker-end="url(#arrow-uncertain)"/>
  </g>
  <g id="layer-nodes">
    <rect id="node_a" x="80" y="235" width="140" height="50" rx="12" fill="#0072B2"/>
    <rect id="node_b" x="420" y="235" width="140" height="50" rx="12" fill="#009E73"/>
    <rect id="node_mid" x="620" y="280" width="120" height="50" rx="12" fill="#334155"/>
    <rect id="node_c" x="800" y="235" width="160" height="50" rx="12" fill="#D55E00"/>
    <rect id="node_gene" x="800" y="510" width="160" height="46" rx="10" fill="#EDE9FE" stroke="#6D28D9"/>
  </g>
  <g id="layer-labels">
    <text id="lbl_a" x="150" y="265" font-size="14" font-weight="600" text-anchor="middle" fill="#FFFFFF">Receptor A</text>
    <text id="lbl_b" x="490" y="265" font-size="14" font-weight="600" text-anchor="middle" fill="#FFFFFF">Kinase B</text>
    <text id="lbl_mid" x="680" y="310" font-size="14" font-weight="600" text-anchor="middle" fill="#FFFFFF">Scaffold M</text>
    <text id="lbl_c" x="880" y="265" font-size="14" font-weight="600" text-anchor="middle" fill="#FFFFFF">Effector C</text>
    <text id="lbl_gene" x="880" y="538" font-size="14" font-style="italic" text-anchor="middle" fill="#1E1B4B">TargetGene</text>
    <text id="lbl_q" x="896" y="410" font-size="13" font-weight="700" fill="#475569">?</text>
  </g>
  <g id="layer-legend">
    <rect id="legend-bg" x="40" y="610" width="520" height="60" rx="8" fill="#F8FAFC" stroke="#CBD5E1"/>
    <text x="60" y="645" font-size="13" fill="#0F172A">Legend: Solid arrow = Activate | T-bar = Inhibit | Dashed ? = Uncertain</text>
  </g>
</svg>
"""


class TestGeometryEyeV3(unittest.TestCase):
    def test_01_env_check(self) -> None:
        out = run_cli("env-check")
        self.assertEqual(out["command"], "env-check")
        self.assertIn("python_libs", out)
        self.assertIn("cli_tools", out)

    def test_02_clean_svg_passes_including_curved_detour(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            svg = td_p / "clean.svg"
            svg.write_text(CLEAN_SVG, encoding="utf-8")
            out = run_cli("render-and-see", "--svg", str(svg), "--out-dir", str(td_p / "out"))
            self.assertTrue(out["passed"], f"Expected clean SVG to pass, got issues: {out['issues']}")
            eye = out["svg_geometry_eye"]
            self.assertEqual(eye["dangling_refs"], [])
            self.assertEqual(eye["box_text_overflows"], [])
            self.assertEqual(eye["node_box_overlaps"], [])
            self.assertEqual(eye["edge_text_collisions"], [])
            self.assertEqual(eye["edge_node_collisions"], [])
            self.assertIn("TargetGene", eye["italic_genes"])
            self.assertTrue(eye["tbar_markers_present"])

    def test_03_catches_dangling_overflow_overlap_collision_and_contrast(self) -> None:
        bad_svg = """<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 500" width="800" height="500">
  <defs/>
  <g id="layer-edges">
    <path id="e_bad" d="M 100 200 C 250 200 350 200 600 200" fill="none" stroke="#000000" marker-end="url(#missing-marker)"/>
  </g>
  <g id="layer-nodes">
    <rect id="n1" x="60" y="180" width="70" height="40" fill="#EEEEEE"/>
    <rect id="n2" x="300" y="180" width="120" height="40" fill="#334155"/>
    <rect id="n3" x="340" y="190" width="120" height="40" fill="#334155"/>
  </g>
  <g id="layer-labels">
    <text x="95" y="205" font-size="14" text-anchor="middle" fill="#CCCCCC">VeryLongProteinNameOverflow</text>
    <text x="360" y="205" font-size="14" text-anchor="middle" fill="#FFFFFF">MidObstacle</text>
  </g>
</svg>"""
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            svg = td_p / "bad.svg"
            svg.write_text(bad_svg, encoding="utf-8")
            out = run_cli("render-and-see", "--svg", str(svg), "--out-dir", str(td_p / "out"))
            self.assertFalse(out["passed"])
            eye = out["svg_geometry_eye"]
            self.assertIn("missing-marker", eye["dangling_refs"])
            self.assertTrue(len(eye["box_text_overflows"]) >= 1)
            self.assertTrue(len(eye["node_box_overlaps"]) >= 1)
            self.assertTrue(len(eye["edge_node_collisions"]) >= 1)
            self.assertTrue(len(eye["edge_text_collisions"]) >= 1)
            self.assertTrue(len(eye["low_contrast_texts"]) >= 1)
            self.assertTrue(any("node_box_overlaps" in w for w in out["warnings"]))
            self.assertTrue(any("edge_node_collisions" in w for w in out["warnings"]))

    def test_03b_multidomain_receptor_does_not_false_fail(self) -> None:
        receptor_svg = """<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 500" width="800" height="500">
  <defs>
    <marker id="arrow-activate" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto">
      <path d="M 0 1.2 L 9 5 L 0 8.8 z" fill="#0072B2"/>
    </marker>
  </defs>
  <g id="layer-compartments"><rect id="canvas-bg" x="0" y="0" width="800" height="500" fill="#FFFFFF"/></g>
  <g id="layer-nodes">
    <rect id="rtk_ectodomain" x="300" y="100" width="120" height="50" rx="10" fill="#0369A1"/>
    <rect id="rtk_tm" x="340" y="135" width="40" height="70" rx="6" fill="#0C4A6E"/>
    <rect id="rtk_kinase" x="300" y="190" width="120" height="50" rx="10" fill="#0072B2"/>
  </g>
  <g id="layer-labels">
    <text x="360" y="130" font-size="13" text-anchor="middle" fill="#FFFFFF">Ectodomain</text>
    <text x="360" y="220" font-size="13" text-anchor="middle" fill="#FFFFFF">Kinase Dom</text>
  </g>
  <g id="layer-legend"><text x="40" y="460" font-size="12" fill="#0F172A">Legend: Activation</text></g>
</svg>"""
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            svg = td_p / "rtk.svg"
            svg.write_text(receptor_svg, encoding="utf-8")
            out = run_cli("render-and-see", "--svg", str(svg), "--out-dir", str(td_p / "out"))
            self.assertTrue(out["passed"], f"Multi-domain receptor should pass without false-fail: {out['issues']}")
            self.assertTrue(any("node_box_overlaps" in w for w in out["warnings"]))

    def test_04_edit_svg_and_diff_preserve_geometry(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            src = td_p / "orig.svg"
            dst = td_p / "edited.svg"
            diff_json = td_p / "edit_diff.json"
            src.write_text(CLEAN_SVG, encoding="utf-8")

            ed = run_cli(
                "edit-svg",
                "--input", str(src),
                "--output", str(dst),
                "--replace-text", "Kinase B=MAPK1",
                "--set-attr", "e1:marker-end=url(#tbar-inhibit)",
                "--diff-out", str(diff_json),
            )
            self.assertTrue(ed["passed"])
            self.assertEqual(ed["change_count"], 2)
            self.assertTrue(diff_json.is_file())

            df = run_cli("diff", "--before", str(src), "--after", str(dst))
            self.assertGreaterEqual(df["preserved_geometry_ratio"], 0.85)
            self.assertIn("e1", df["modified_ids"])
            self.assertIn("MAPK1", df["added_texts"])
            self.assertIn("Kinase B", df["removed_texts"])

    def test_05_validate_nested_contract_and_file_existence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            out_dir = td_p / "out"
            out_dir.mkdir()
            (out_dir / "pathway.svg").write_text(CLEAN_SVG, encoding="utf-8")

            case_json = td_p / "case.json"
            case_json.write_text(json.dumps({
                "case_id": "case_bio_01",
                "output_contract": {
                    "case_id": "string",
                    "status": "string",
                    "artifacts": {"svg": "path"},
                    "uncertainty": "list",
                },
            }), encoding="utf-8")

            res_ok = out_dir / "result.json"
            res_ok.write_text(json.dumps({
                "case_id": "case_bio_01",
                "status": "success",
                "artifacts": {"svg": "pathway.svg"},
                "uncertainty": [],
            }), encoding="utf-8")
            v_ok = run_cli("validate", "--result", str(res_ok), "--case", str(case_json), "--output-dir", str(out_dir))
            self.assertTrue(v_ok["valid"], f"Expected valid result, got: {v_ok}")

            res_bad = out_dir / "result_bad.json"
            res_bad.write_text(json.dumps({
                "case_id": "wrong_id",
                "status": "success",
                "artifacts": {"svg": "missing.svg"},
            }), encoding="utf-8")
            v_bad = run_cli("validate", "--result", str(res_bad), "--case", str(case_json), "--output-dir", str(out_dir))
            self.assertFalse(v_bad["valid"])
            self.assertFalse(v_bad["case_id_ok"])
            self.assertIn("uncertainty", v_bad["missing_contract_keys"])
            self.assertIn("missing.svg", v_bad["missing_referenced_files"])


if __name__ == "__main__":
    unittest.main()
