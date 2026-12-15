# Bio Mechanism & Pathway Diagrams Skill (v3.1)

Publication-grade biological mechanism and signaling pathway diagram skill equipped with a **zero-false-positive Post-Render Geometry Eye** (`scripts/bio_geometry_eye.py`) for text-only AI agents.

## Key Capabilities

1. **Primary-Source Grounding & Uncertainty Separation**
   - Strictly grounded in `/input` primary literature (PDF text, figures, legends, tables) with zero textbook hallucination.
   - Explicitly separates confirmed regulatory edges (solid arrows / flat T-bars) from uncertain or hypothesized links (dashed gray edges with `?` badges and `uncertainty[]` entries).
2. **Nature/Cell-Grade Organic Layered SVG**
   - Ships with a flexible `1400×900` 7-layer SVG starter skeleton (`<defs>` SBGN markers + semantic `<g>` layers) adaptable to vertical compartment cascades, side-by-side condition comparisons, or organelle close-ups.
3. **Zero-False-Positive Post-Render Geometry Eye (`render-and-see`)**
   - **Blocking hard issues (6 zero-false-positive checks)**: `dangling_refs`, `editable_text_count == 0`, `box_text_overflows` (with `suggested_min_w`), true Bezier/polyline sampled `edge_text_collisions`, PyMuPDF `pdf_text_overlaps` / `pdf_boundary_overflows`, and PIL adaptive-background `png_edge_clipped` / `is_blank`.
   - **Non-blocking diagnostic warnings**: `node_box_overlaps`, `edge_node_collisions`, `viewbox_overflows`, and WCAG AA `low_contrast_texts` — reported for inspection without forcing agents to break multi-domain receptors or docked protein complexes.
   - **8-level real rendering cascade**: `rsvg-convert` → `inkscape` → `resvg` → `cairosvg` → `playwright` → `chromium/google-chrome` → `libreoffice+pdftoppm` → `pymupdf`.
4. **Source-Preserving DOM Editing & Nested Contract Validation**
   - `edit-svg` patches existing SVGs in place without disturbing untouched layers, coordinates, or palettes.
   - `diff` computes `preserved_geometry_ratio` alongside ID/text diffs.
   - `validate` checks `case_id`, flat/nested `output_contract` keys, and real output file existence.

## Quick Start

```bash
# 1. Probe environment
python3 -B scripts/bio_geometry_eye.py env-check

# 2. Render SVG to PDF/PNG and run Geometry Eye audit
python3 -B scripts/bio_geometry_eye.py render-and-see --svg pathway.svg --out-dir ./out

# 3. Source-preserving edit + diff
python3 -B scripts/bio_geometry_eye.py edit-svg --input orig.svg --output edited.svg \
  --replace-text "EGFR=ERBB2" --set-attr "e2:marker-end=url(#tbar-inhibit)"

# 4. Validate result.json against case.json
python3 -B scripts/bio_geometry_eye.py validate --result ./out/result.json --case ./case.json --output-dir ./out

# 5. Run unit tests
python3 -B -m unittest discover -s tests -v
```

## Directory Layout

- `SKILL.md` — Core instructions, 4-phase budget pacing, Mode A/B workflow, and `1400×900` layered SVG starter.
- `scripts/bio_geometry_eye.py` — Unified non-blocking CLI (`env-check`, `render-and-see`, `edit-svg`, `diff`, `validate`).
- `references/BIO_VISUAL_SPEC.md` — SBGN notation table, organic SVG & `log2FC` colorbar snippets, and 16-item QA rubric.
- `references/FALLBACKS_AND_PROVENANCE.md` — Synthetic closed-loop example, fallback strategies, and provenance guide.
- `tests/test_geometry_eye.py` — Automated unit and integration test suite.
