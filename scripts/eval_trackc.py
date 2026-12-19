#!/usr/bin/env python
"""Compare Track A alone with the routed engine (Track C where the router sends it) on real PYQs.

For every question both paths run on the same retrieval stack and LLM settings:
  A-only  : app.tracks.recall.answer_question (what the app did before Track C)
  routed  : app.answer.answer (router -> Track C table lookup / statement handler / cited answer)

Each progress line shows the answer key and, separately, what each path chose:
    [  4/21] key=C  TrackA: WRONG (A)  Routed: RIGHT (C)  [C/cited_llm]  pyq...q104
RIGHT = correct option, WRONG = a different option, ABSTAIN = refused to answer,
FAILED = the model's reply could not be used.

Scores per stratum: accuracy over all questions, accuracy over answered ones, wrong answers
(the number that matters for trust) and abstentions; plus how each routed answer was produced
(table lookup, statement check, cited LLM answer) and its trust label.

    uv run python scripts/eval_trackc.py --route-only          # no DB/LLM: routing + table lookups only
    uv run python scripts/eval_trackc.py --show-wrong          # needs DB + Ollama
    uv run python scripts/eval_trackc.py --gold data/eval/trackc_gold.csv --gold data/eval/pyq_gold.csv
    uv run python scripts/eval_trackc.py --split test          # held-out half, run once at the end
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.router import route_question  # noqa: E402
from app.tracks.concept import direct_lookup  # noqa: E402
from app.tracks.concept_table import load_table  # noqa: E402
from app.tracks.statements import parse_statement_question  # noqa: E402
from scripts.eval_answers import extract_stem_and_options, parse_answer_letter  # noqa: E402

GOLD = ROOT / "data" / "eval" / "trackc_gold.csv"
LAST_RUN = ROOT / "data" / "eval" / "last_trackc_run.jsonl"


def load_rows(paths: list[Path], split: str | None, include_broken: bool) -> list[dict]:
    rows: list[dict] = []
    seen: set[str] = set()
    for path in paths:
        with path.open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                if (r.get("keep") or "y").strip().lower() in {"n", "no"}:
                    continue
                if not include_broken and (r.get("answer_ok") or "y").strip().lower() in {"n", "no"}:
                    continue
                if split and (r.get("split") or "").strip() != split:
                    continue
                if r["id"] in seen:
                    continue
                seen.add(r["id"])
                r.setdefault("stratum", r.get("subject", ""))
                r["stratum"] = r.get("stratum") or r.get("subject", "")
                rows.append(r)
    return rows


def verdict(result, expected: str | None) -> str:
    if not result.valid_json:
        return "error"
    if not result.covered:
        return "abstained"
    return "correct" if result.selected_option == expected else "wrong"


def how_answered(result) -> str:
    if result.model == "track-c-table":
        return "table_lookup"
    if (result.warning or "").startswith("statement_check") or result.reasoning.startswith(
        ("Statement ", "Option ")
    ):
        return "statement_check"
    return "cited_llm"


TAGS = {"correct": "RIGHT", "wrong": "WRONG", "abstained": "ABSTAIN", "error": "FAILED"}


def show(outcome: str, got: str | None) -> str:
    """'RIGHT (A)', 'WRONG (B)', 'ABSTAIN', 'FAILED': each path's own answer, never shared."""
    tag = TAGS[outcome]
    return f"{tag} ({got})".ljust(11) if got else tag.ljust(11)


def summary(label: str, recs: list[dict], key: str) -> str:
    n = len(recs)
    if not n:
        return f"{label:<22} (none)"
    c = Counter(r[key] for r in recs)
    answered = c["correct"] + c["wrong"]
    return (
        f"{label:<22} n={n:<3} acc={c['correct'] / n:6.1%}  "
        f"answered_acc={(c['correct'] / answered if answered else 0):6.1%} ({c['correct']}/{answered})  "
        f"wrong={c['wrong']:<2} abstain={c['abstained']:<2} err={c['error']}"
    )


def route_only(rows: list[dict]) -> None:
    table = load_table()
    routes, kinds = Counter(), Counter()
    lookups = []
    for r in rows:
        stem, opts = extract_stem_and_options(r)
        route = route_question(stem, opts, r.get("subject"))
        routes[(r["stratum"], route.track, route.reason)] += 1
        sq = parse_statement_question(stem, opts)
        if sq:
            kinds[sq.kind] += 1
        if route.track == "C":
            hit = direct_lookup(stem, opts, table)
            if hit:
                expected = parse_answer_letter(r["answer"])
                lookups.append((r["id"], hit[0], expected, hit[1].id, hit[2]))
    print("Routing:")
    for (stratum, track, reason), n in sorted(routes.items()):
        print(f"  {stratum:<20} -> {track} ({reason}): {n}")
    print("Statement-type questions:", dict(kinds) or "none")
    print(f"Table lookups (answered in code, no LLM): {len(lookups)}")
    for qid, got, exp, rid, kind in lookups:
        print(f"  {'OK ' if got == exp else 'ERR'} {qid}: {kind} via {rid} -> {got} (key {exp})")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gold", type=Path, action="append", help="gold CSV (repeatable); default trackc_gold.csv")
    ap.add_argument("--split", choices=["dev", "test"])
    ap.add_argument("--route-only", action="store_true", help="no DB/LLM: routing and table lookups only")
    ap.add_argument("--include-broken", action="store_true")
    ap.add_argument("-k", type=int, default=5)
    ap.add_argument("--model", help="override Ollama model")
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--show-wrong", action="store_true")
    args = ap.parse_args()

    rows = load_rows(args.gold or [GOLD], args.split, args.include_broken)
    if args.limit:
        rows = rows[: args.limit]
    if not rows:
        sys.exit("No questions match those filters.")
    print(f"{len(rows)} questions")
    if args.route_only:
        route_only(rows)
        return

    import psycopg

    from app.answer import answer
    from app.config import settings
    from app.services.embeddings import EmbeddingError
    from app.services.llm import LLMError, OllamaClient
    from app.tracks.recall import answer_question

    client = OllamaClient(model=args.model) if args.model else OllamaClient()
    records: list[dict] = []
    try:
        with psycopg.connect(settings.database_url) as conn, LAST_RUN.open("w", encoding="utf-8") as out:
            for i, r in enumerate(rows, 1):
                stem, opts = extract_stem_and_options(r)
                expected = parse_answer_letter(r["answer"])
                common = dict(options=opts, subject=r.get("subject"), k=args.k, llm=client,
                              temperature=args.temperature, seed=args.seed)
                t0 = time.perf_counter()
                base = answer_question(conn, stem, **common)
                t1 = time.perf_counter()
                routed = answer(conn, stem, **common)
                t2 = time.perf_counter()
                rec = {
                    "id": r["id"], "stratum": r["stratum"], "expected": expected,
                    "a_only": verdict(base, expected), "a_only_got": base.selected_option,
                    "routed": verdict(routed, expected), "routed_got": routed.selected_option,
                    "track": routed.track, "label": routed.label, "how": how_answered(routed),
                    "routed_answer": routed.answer, "routed_reasoning": routed.reasoning,
                    "routed_warning": routed.warning,
                    "citations": [c.format_short() for c in routed.unique_citations()],
                    "a_only_s": round(t1 - t0, 2), "routed_s": round(t2 - t1, 2),
                }
                records.append(rec)
                out.write(json.dumps(rec, ensure_ascii=False) + "\n")
                out.flush()
                print(
                    f"[{i:>3}/{len(rows)}] key={expected}  "
                    f"TrackA: {show(rec['a_only'], rec['a_only_got'])}  "
                    f"Routed: {show(rec['routed'], rec['routed_got'])} "
                    f"[{rec['track']}/{rec['how']}]  {r['id']}"
                )
    except (EmbeddingError, LLMError) as exc:
        sys.exit(f"\nAborted: {exc}")

    groups: dict[str, list[dict]] = defaultdict(list)
    for rec in records:
        groups[rec["stratum"]].append(rec)
    print("\nTrack A only:")
    for g, recs in sorted(groups.items()):
        print("  " + summary(g, recs, "a_only"))
    print("  " + summary("ALL", records, "a_only"))
    print("\nRouted (Track C where routed):")
    for g, recs in sorted(groups.items()):
        print("  " + summary(g, recs, "routed"))
    print("  " + summary("ALL", records, "routed"))
    by_how: dict[str, list[dict]] = defaultdict(list)
    for rec in records:
        by_how[rec["how"]].append(rec)
    print("\nRouted answers by method:")
    for h, recs in sorted(by_how.items()):
        print("  " + summary(h, recs, "routed"))
    print("Labels:", dict(Counter(r["label"] for r in records)))
    changed = [r for r in records if r["a_only"] != r["routed"]]
    print(f"\nQuestions whose outcome changed: {len(changed)}")
    for r in changed:
        print(f"  {r['id']}: A-only {r['a_only']} -> routed {r['routed']} ({r['how']})")
    if args.show_wrong:
        print("\nWrong or abstained (routed):")
        for r in records:
            if r["routed"] in {"wrong", "abstained"}:
                print(
                    f"--- {r['id']} key={r['expected']} routed chose {r['routed_got'] or '-'} "
                    f"(Track A chose {r['a_only_got'] or '-'}) [{r['how']}, {r['label']}]"
                )
                print("   ", (r["routed_reasoning"] or r["routed_answer"])[:400].replace("\n", "\n    "))
    print(f"\nPer-question records: {LAST_RUN}")


if __name__ == "__main__":
    main()
