"""Compare against hand-authored expected canonical values and exact results."""

import json
from collections import Counter
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.tracks.track_b.solver import solve_numerical_question


def evaluate(split):
    counts = Counter()
    coverage = Counter()
    for row in json.loads(
        (ROOT / "data/track_b/typed.json").read_text(encoding="utf8")
    ):
        if row["split"] != split:
            continue
        answer = solve_numerical_question(row["question"])
        solved = answer["status"] == "solved"
        counts["requests"] += 1
        if "template" in row:
            counts["supported"] += 1
            matched = answer.get("template_id") == row["template"]
            counts["matched"] += matched
            given = matched and list(answer["givens"].values()) == row["givens"]
            counts["extracted"] += given
            ok = (
                given
                and answer["result"]["exact"] == row["exact"]
                and answer["selected_option"] == row["option"]
            )
            if row["option"]:
                counts["mcqs"] += 1
                counts["selected"] += answer.get("selected_option") == row["option"]
            counts["correct"] += ok
            coverage[row["template"]] += ok
        else:
            counts["negative"] += 1
            ok = not solved
            counts["refused"] += ok
        counts["wrong_solved"] += solved and not ok
        if not ok:
            print(row["question"], answer.get("reason", answer.get("givens")))
    print(split, dict(counts), dict(coverage))
    return counts["correct"] + counts["refused"] != counts["requests"]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    raise SystemExit(any([evaluate("dev"), evaluate("held"), evaluate("blind")]))
