import argparse
import sys
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.tracks import computation as engine  # noqa: E402


def evaluate(samples: int) -> bool:
    lines = [
        "# Track B evaluation",
        "",
        f"Seeds 0 through {samples - 1} for each template. Time includes retries and excludes validation. Incorrect counts include any failed independent validation. Generation failures are separate. Rates use generated questions.",
        "",
        "| Template | Generated | Correct | Incorrect | Wrong % | Duplicates | Unit failures | Generation failures | Mean ms per attempt |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    failures = []
    totals = [0] * 7

    def row(name, generated, correct, incorrect, dupes, units, failed, elapsed):
        rate = f"{incorrect * 100 / generated:.4f}" if generated else "N/A"
        lines.append(
            f"| {name} | {generated} | {correct} | {incorrect} | {rate} | {dupes} | {units} | {failed} | {1000 * elapsed / (generated + failed):.3f} |"
        )

    for key in engine.list_templates():
        spec = engine.get_template(key)
        correct = duplicates = units = failed = 0
        elapsed = 0
        for seed in range(samples):
            start = perf_counter()
            try:
                q = engine.generate_question(key, seed)
            except Exception as e:
                failed += 1
                failures.append(f"- {key} seed {seed} generation {e!r}")
                continue
            finally:
                elapsed += perf_counter() - start
            try:
                duplicate = len(set(q.options.values())) != 4
                duplicates += duplicate
                bad_unit = (
                    q.unit != spec.unit
                    or any(g.unit != spec.inputs[k].unit for k, g in q.givens.items())
                    or any(not v.endswith(" " + spec.unit) for v in q.options.values() if spec.unit)
                )
                units += bad_unit
                if not (duplicate or bad_unit) and engine.validate_question(q):
                    correct += 1
                else:
                    failures.append(
                        f"- {key} seed {seed} validation failed, duplicate={duplicate}, units={bad_unit}"
                    )
            except Exception as e:
                failures.append(f"- {key} seed {seed} validation {e!r}")
        generated = samples - failed
        metrics = [generated, correct, generated - correct, duplicates, units, failed, elapsed]
        row(key, *metrics)
        print(lines[-1], flush=True)
        totals = [a + b for a, b in zip(totals, metrics, strict=True)]
    row("Overall", *totals)
    print(lines[-1])
    lines += [
        "",
        "## Failing seeds",
        "",
        *(failures or ["None."]),
        "",
        "## Scope",
        "",
        "The suite checks inverse identities or separate reference calculations and displayed options. Samples may repeat inputs. No coverage measurement or textbook verification. Review references and question wording with a teacher before publication.",
    ]
    Path(__file__).resolve().parents[1].joinpath("docs/TEST_REPORT.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )
    return bool(failures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=int, default=1000)
    args = parser.parse_args()
    if args.samples < 1:
        parser.error("samples must be positive")
    raise SystemExit(evaluate(args.samples))
