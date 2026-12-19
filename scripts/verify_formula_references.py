"""List candidate evidence. No changes to the reference file or database."""

import argparse
import json
import sys
from pathlib import Path
import psycopg
import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.config import settings
from app.tracks.track_b.computation import INDEX, reference


def discover(db, pdfs):
    manifest = json.loads(
        (ROOT / "data/ncert/manifest.json").read_text(encoding="utf8")
    )["chapters"]
    for t in INDEX.values():
        ref = reference(t)
        print(
            "\n#",
            t.template_id,
            ref.formula,
            "verified" if ref.verified else "unverified",
        )
        topic = t.topic.replace("ohms law", "ohm").replace("ph", "pH")
        for chapter in manifest:
            if chapter["subject"] != t.subject or chapter["class_level"] != t.grade:
                continue
            if chapter["chapter_title"].lower() != t.chapter.lower() and not (
                t.chapter == "Kinematics"
                and "straight line" in chapter["chapter_title"].lower()
            ):
                continue
            print(
                "Candidate chapter", chapter["chapter_code"], chapter["chapter_title"]
            )
            if db:
                rows = db.execute(
                    """SELECT chunk_id,section_title,page_number,left(content,220)
                    FROM ncert_chunks WHERE chapter_code=%s AND content_tsv @@ plainto_tsquery('english',%s)
                    ORDER BY page_number,chunk_id LIMIT 3""",
                    (chapter["chapter_code"], topic),
                )
                for row in rows:
                    print("Chunk, section, stored page, excerpt", row)
            path = settings.docs_root / chapter["file"]
            if pdfs and path.is_file():
                with pymupdf.open(path) as doc:
                    for page in doc:
                        if page.search_for(topic):
                            print("PDF page (1-based)", page.number + 1)
            elif pdfs:
                print("PDF unavailable")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--database", action="store_true")
    p.add_argument("--pdfs", action="store_true")
    a = p.parse_args()
    if a.database:
        try:
            with psycopg.connect(
                settings.database_url,
                connect_timeout=3,
                options="-c default_transaction_read_only=on",
            ) as conn:
                discover(conn, a.pdfs)
        except psycopg.Error:
            print(
                "Database unavailable. Checking manifest only and any requested PDFs."
            )
            discover(None, a.pdfs)
    else:
        discover(None, a.pdfs)
