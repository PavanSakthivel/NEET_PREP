"""Reviewed formula metadata is local and independent of retrieval."""

import json
from pathlib import Path

from .base import FormulaReference

INDEX = {
    key: FormulaReference.model_validate(value)
    for key, value in json.loads(
        (
            Path(__file__).resolve().parents[3] / "data/track_b/formula_references.json"
        ).read_text(encoding="utf-8")
    ).items()
}


def reference(t):
    ref = INDEX[t.template_id]
    if (ref.subject, ref.grade, ref.formula, ref.chapter) != (
        t.subject,
        t.grade,
        t.formula,
        t.chapter,
    ):
        raise ValueError("Reference does not match template")
    if ref.verified and not all(
        (ref.edition, ref.chapter_code, ref.section, ref.page, ref.pdf_page)
    ):
        raise ValueError("Incomplete reviewed reference")
    return ref
