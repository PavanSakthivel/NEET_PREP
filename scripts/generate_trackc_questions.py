#!/usr/bin/env python
"""Generate Track C practice questions (organic named reactions + physics conceptual).

  table   Questions built from data/track_c/reactions.yaml. No LLM; keys come from the table.
  chunks  One question per NCERT chunk: the local model (Ollama) writes it, a second model on a
          free-tier API (VERIFIER_* in .env) answers it blind. "verified" only if they agree and
          both supporting quotes are in the chunk; everything else is kept as "unverified".
  models  List the models your verifier endpoint offers (to pick VERIFIER_MODEL).

Chunks come straight from the chapter PDFs through the ingestion parser (no database needed),
with the same page numbers, sections and chunk_index as the stored chunks.

    uv run python scripts/generate_trackc_questions.py table
    uv run python scripts/generate_trackc_questions.py models
    uv run python scripts/generate_trackc_questions.py chunks --stratum organic --per-chapter 5
    uv run python scripts/generate_trackc_questions.py chunks --chapters keph102,leph201 --limit 20
    uv run python scripts/generate_trackc_questions.py chunks --stratum physics --dry-run

Output is JSONL under data/track_c/generated/. The chunks command is resumable: chunks already
in the output file are skipped, so a run stopped by a free-tier daily limit can be continued.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402
from app.services.llm import LLMError, OllamaClient, OpenAICompatClient  # noqa: E402
from app.tracks.concept_bank import generate_from_chunk, table_questions  # noqa: E402
from app.tracks.concept_table import load_table  # noqa: E402

OUT_DIR = ROOT / "data" / "track_c" / "generated"
MANIFEST = ROOT / "data" / "ncert" / "manifest.json"
ORGANIC = ["kech202", "kech203", "lech201", "lech202", "lech203", "lech204", "lech205"]


def chapters_for(args) -> list[dict]:
    manifest = json.loads(MANIFEST.read_text("utf-8"))["chapters"]
    if args.chapters:
        wanted = [c.strip() for c in args.chapters.split(",") if c.strip()]
    elif args.stratum == "organic":
        wanted = ORGANIC
    else:
        wanted = [c["chapter_code"] for c in manifest if c["subject"] == "physics" and c["include"]]
    by_code = {c["chapter_code"]: c for c in manifest}
    missing = [c for c in wanted if c not in by_code]
    if missing:
        sys.exit(f"Unknown chapter codes: {missing}")
    return [by_code[c] for c in wanted]


def cmd_table(args) -> None:
    qs = table_questions(load_table(), seed=args.seed)
    out = args.out or OUT_DIR / "table_questions.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for q in qs:
            f.write(q.model_dump_json() + "\n")
    print(f"Wrote {len(qs)} table questions to {out}")
    print("By template:", dict(Counter(q.template for q in qs)))
    print("By trust:", dict(Counter(q.trust for q in qs)), "(rows become verified after review)")


def cmd_models(_args) -> None:
    try:
        client = OpenAICompatClient(model=settings.verifier_model or "unset")
        for m in client.list_models():
            print(m)
    except LLMError as exc:
        sys.exit(str(exc))


def cmd_chunks(args) -> None:
    from scripts.ingest_ncert import build_chunks

    out = args.out or OUT_DIR / "chunk_questions.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    done: set[tuple[str, int]] = set()
    if out.exists():
        for line in out.read_text("utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                done.add((rec["chapter_code"], rec["chunk_index"]))

    rng = random.Random(args.seed)
    todo: list[dict] = []
    for entry in chapters_for(args):
        pdf = args.docs_root / entry["file"]
        if not pdf.exists():
            sys.exit(f"Cannot read {pdf} (set --docs-root)")
        chunks, _ = build_chunks(entry, pdf)
        chunks = [c for c in chunks if len(c.content.split()) >= 80]  # skip fragments
        picked = rng.sample(chunks, min(args.per_chapter, len(chunks)))
        for c in sorted(picked, key=lambda c: c.chunk_index):
            if (c.chapter_code, c.chunk_index) not in done:
                todo.append({
                    "subject": c.subject, "chapter_code": c.chapter_code,
                    "page_number": c.page_number, "section_title": c.section_title,
                    "chunk_index": c.chunk_index, "content": c.content,
                })
    if args.limit:
        todo = todo[: args.limit]
    print(f"{len(todo)} chunks to process ({len(done)} already in {out.name})")
    if args.dry_run:
        for c in todo[:10]:
            print(f"  {c['chapter_code']} #{c['chunk_index']} p.{c['page_number']} {c['section_title']}: {c['content'][:90]}...")
        return

    generator = OllamaClient(model=args.generator_model) if args.generator_model else OllamaClient()
    verifier = None
    if not args.no_verify:
        try:
            verifier = OpenAICompatClient()
        except LLMError as exc:
            sys.exit(f"{exc}\n(or pass --no-verify to keep everything 'unverified')")
        if verifier.model == generator.model:
            sys.exit("The verifier must be a different model from the generator.")

    stats = Counter()
    with out.open("a", encoding="utf-8") as f:
        for i, chunk in enumerate(todo, 1):
            try:
                q = generate_from_chunk(generator, chunk, verifier=verifier, seed=args.seed)
            except LLMError as exc:
                print(f"Stopped at chunk {i}/{len(todo)}: {exc}\nRe-run the same command to continue.")
                break
            if q is None:
                stats["skipped"] += 1
                # Record the skip so a resumed run does not retry it.
                f.write(json.dumps({"chapter_code": chunk["chapter_code"], "chunk_index": chunk["chunk_index"], "skipped": True}) + "\n")
                print(f"[{i}/{len(todo)}] skip {chunk['chapter_code']} #{chunk['chunk_index']}")
                continue
            stats[q.trust] += 1
            f.write(q.model_dump_json() + "\n")
            f.flush()
            why = "; ".join(q.verification.get("problems", [])) or "all checks passed"
            print(f"[{i}/{len(todo)}] {q.trust:<10} {chunk['chapter_code']} #{chunk['chunk_index']}: {why}")
    print("\nSummary:", dict(stats))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("table")
    t.add_argument("--seed", type=int, default=0)
    t.add_argument("--out", type=Path)
    sub.add_parser("models")
    c = sub.add_parser("chunks")
    g = c.add_mutually_exclusive_group(required=True)
    g.add_argument("--stratum", choices=["organic", "physics"])
    g.add_argument("--chapters", help="comma-separated chapter codes, e.g. keph102,leph201")
    c.add_argument("--per-chapter", type=int, default=5)
    c.add_argument("--limit", type=int)
    c.add_argument("--seed", type=int, default=42)
    c.add_argument("--generator-model", help="Ollama model (default LOCAL_LLM_MODEL)")
    c.add_argument("--no-verify", action="store_true", help="skip the second model; all unverified")
    c.add_argument("--dry-run", action="store_true", help="list the chunks that would be used")
    c.add_argument("--docs-root", type=Path, default=settings.docs_root)
    c.add_argument("--out", type=Path)
    args = ap.parse_args()
    {"table": cmd_table, "models": cmd_models, "chunks": cmd_chunks}[args.cmd](args)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
