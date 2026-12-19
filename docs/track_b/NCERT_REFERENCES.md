# Reviewing NCERT references

Run from the repository root.

    uv run python scripts/verify_formula_references.py
    uv run python scripts/verify_formula_references.py --database --pdfs

The first command compares subject, class_level and chapter title in data/ncert/manifest.json with provisional entries in data/track_b/formula_references.json. Kinematics searches the straight-line chapter. The optional PostgreSQL connection requests read-only transactions and searches ncert_chunks.content_tsv with bound parameters. This avoids the embedding service. The script prints candidate chunk IDs, section titles, stored page numbers and excerpts. PDF text matching uses DOCS_ROOT from app.config and manifest-relative paths. Scans and formula images can defeat text matching.

A reviewer must inspect the original edition and confirm the actual relation, variable definitions, units, sign and domain assumptions. Record the manifest chapter_code, edition, section title and any printed section_number. Record page as the printed page and pdf_page as the one-based viewer page. Check stored page_number against both before copying it. A keyword hit or a neighboring discussion is insufficient. Keep unknown fields null. Set verified only after review, rerun the discovery tool and update the unverified test fixtures when approving a source. The loader checks subject, class, formula and chapter. Verified entries automatically add a source line to feedback.

The local run found candidate chapters. PostgreSQL and the requested PDF files were unavailable. Every entry is provisional. The result contains metadata with verified=false for compatibility. Render a citation only when verified=true. Never commit textbook files or secrets.
