"""Run a numerical question without Ollama or PostgreSQL."""

import argparse
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.tracks.track_b.solver import solve_numerical_question

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--subject", choices=["physics", "chemistry"])
    args = parser.parse_args()
    response = solve_numerical_question(args.question, subject=args.subject)
    if args.json:
        print(json.dumps(response, ensure_ascii=False, indent=2))
    elif response["status"] == "solved":
        print(*response["result"]["steps"], sep="\n")
        if response["selected_option"]:
            print("Option", response["selected_option"])
    else:
        print(response["status"], response["reason"])
