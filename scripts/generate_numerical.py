import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.tracks.track_b import computation as engine  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Generate Track B practice questions")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--list", action="store_true")
    mode.add_argument("--subject", choices=["physics", "chemistry"])
    mode.add_argument("--template")
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument(
        "--mode",
        choices=["standard", "conceptual", "easy", "medium", "hard"],
        default="standard",
    )
    seen = set()
    parser.add_argument("--seed", type=int)
    parser.add_argument("--difficulty", choices=["easy", "medium", "hard"])
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--show-solution", action="store_true")
    a = parser.parse_args()
    if a.list:
        print(
            json.dumps(engine.list_templates(include_variants=True))
            if a.json
            else "\n".join(engine.list_templates(include_variants=True))
        )
        return
    if a.count < 1 or (a.template and a.difficulty):
        parser.error("Use positive counts and filter difficulty only with subject")
    try:
        questions = (
            [
                engine.generate_question(
                    a.template,
                    None if a.seed is None else a.seed + i,
                    mode=a.mode,
                    seen=seen,
                )
                for i in range(a.count)
            ]
            if a.template
            else engine.generate_questions(
                a.subject, a.count, a.difficulty, a.seed, mode=a.mode
            )
        )
    except (ValueError, RuntimeError) as e:
        parser.error(str(e))
    if a.json:
        print(
            json.dumps(
                [
                    q.model_dump(by_alias=True) if a.show_solution else q.student()
                    for q in questions
                ],
                indent=2,
            )
        )
        return
    for i, q in enumerate(questions, 1):
        print(f"\n{i}. {q.question}")
        for k, v in q.options.items():
            print(f"  {k}. {v}")
        if a.show_solution:
            print("Answer", q.selected_option, *q.steps, sep="\n")
            for k, d in q.distractors.items():
                print(f"{k}: {d.explanation}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
