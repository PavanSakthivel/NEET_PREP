import argparse

import sys
from collections import Counter
from itertools import product
from pathlib import Path
from random import Random
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.tracks.track_b import computation as engine  # noqa: E402


from app.tracks.track_b.formatting import display_unit


def probe_margins(spec):
    """Find one valid MCQ per value, varying other fields over choices and endpoints."""
    domains = {
        name: v.choices or (v.maximum_tick, v.minimum_tick)
        for name, v in spec.inputs.items()
    }
    rng = Random(0)
    for name, v in spec.inputs.items():
        targets = v.choices or range(v.minimum_tick, v.maximum_tick + 1)
        infeasible = []
        blocked = []
        for target in targets:
            axes = [(target,) if name == k else domain for k, domain in domains.items()]
            feasible = False
            for raw in product(*axes):
                givens = {
                    k: engine.GivenValue(
                        value=x if var.divisor == 1 else x / var.divisor, unit=var.unit
                    )
                    for (k, var), x in zip(spec.inputs.items(), raw, strict=True)
                }
                args = tuple(var.read(givens[k]) for k, var in spec.inputs.items())
                if not spec.condition(*args):
                    continue
                feasible = True
                q = engine.assemble(spec, givens, args, rng, engine.GenerationStats())
                if q is not None and engine.validate_question(q):
                    break
            else:
                (blocked if feasible else infeasible).append(target)
        yield name, len(targets), infeasible, blocked


def evaluate(samples: int) -> bool:
    lines = [
        "# Track B evaluation",
        "",
        f"Each template uses {samples} seeds starting at 100000 times its zero-based index. Time includes retries and excludes validation. Incorrect counts include any failed independent validation. Generation failures are separate. Rates use generated questions.",
        "",
        "| Template | Generated | Correct | Incorrect | Wrong % | Duplicates | Unit failures | Generation failures | Mean ms per seed |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    failures = []
    probes = [
        "## Separate reachability audit",
        "",
        "Each marginal value (every integer or decimal tick or listed choice) is tested with other inputs drawn from endpoints and discrete choices until a validated MCQ is found. These probes are excluded from seeded totals. No valid context means no such combination met the physical constraints. Blocked means an allowed context existed but no validated question was found.",
        "",
        "| Template | Field | Reached / declared | No valid context | Blocked |",
        "|---|---|---:|---|---|",
    ]
    diversity = [
        "## Sampling and distractors",
        "",
        "Inputs are ordered given-value tuples within each template. Repeats count additional samples of the same tuple regardless of choice order. Different inputs can have the same answer. Stems count distinct question text. Overall totals sum per-template counts.",
        "",
        "| Template | Unique inputs | Repeats | Unique stems | Wordings | Problems | A | B | C | D | Retries | Invalid draws | Collisions | Invalid candidates | Exhausted pools |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    coverage = [
        "## Input coverage in seeded samples",
        "",
        "Choice counts show actual occurrences. Bounds show hits at each inclusive endpoint. Distinct values count sampled marginal values, not joint coverage. Integer ranges include values excluded by physical constraints, such as zero focal length.",
        "",
        "| Template | Input | Kind | Distinct | Value (hits) | Missing choices or bounds |",
        "|---|---|---|---:|---|---|",
    ]
    combined = Counter()

    def diversity_row(key, counts):
        diversity.append(
            "| "
            + key
            + " | "
            + " | ".join(
                str(counts[k])
                for k in (
                    "inputs",
                    "repeats",
                    "stems",
                    "variants",
                    "problems",
                    "A",
                    "B",
                    "C",
                    "D",
                    "retries",
                    "invalid_inputs",
                    "collisions",
                    "invalid_candidates",
                    "exhausted_pools",
                )
            )
            + " |"
        )

    totals = [0] * 7

    def row(name, generated, correct, incorrect, dupes, units, failed, elapsed):
        rate = f"{incorrect * 100 / generated:.4f}" if generated else "N/A"
        lines.append(
            f"| {name} | {generated} | {correct} | {incorrect} | {rate} | {dupes} | {units} | {failed} | {1000 * elapsed / (generated + failed):.3f} |"
        )

    quality = Counter()
    for index, key in enumerate(engine.list_templates()):
        spec = engine.get_template(key)
        for field, size, excluded, blocked in probe_margins(spec):
            reached = size - len(excluded) - len(blocked)
            probes.append(
                f"| {key} | {field} | {reached}/{size} | {excluded or 'None'} | {blocked or 'None'} |"
            )
            if blocked:
                failures.append(f"- Probe {key} {field} blocked values {blocked}")
        correct = duplicates = units = failed = 0
        stats = engine.GenerationStats()
        combinations = set()
        problems = set()
        variants = set()
        stems = set()
        labels = Counter()
        seen = {name: Counter() for name in spec.inputs}
        elapsed = 0
        for seed in range(samples):
            start = perf_counter()
            try:
                q = engine.generate_question(
                    key, index * 100000 + seed, stats=stats, mode="standard"
                )
            except (ArithmeticError, ValueError, RuntimeError) as e:
                failed += 1
                failures.append(
                    f"- {key} seed {index * 100000 + seed} generation {e!r}"
                )
                continue
            finally:
                elapsed += perf_counter() - start
            try:
                problems.add(engine.fingerprint(q))
                args = engine.values(spec, q.givens)
                quality["zero input"] += int(0 in args)
                quality["zero answer"] += int(q.exact == "0")
                quality["trivial"] += int(engine.trivial(spec, args))
                quality["boundary"] += int(
                    any(
                        x in (v.low, v.high)
                        for x, v in zip(args, spec.inputs.values(), strict=True)
                        if not v.choices and v.divisor == 1
                    )
                )
                combinations.add(tuple(q.givens[name].value for name in spec.inputs))
                variants.add(q.variant)
                stems.add(q.question)
                labels[q.selected_option] += 1
                for name, g in q.givens.items():
                    seen[name][g.value] += 1
                duplicate = len(set(q.options.values())) != 4
                duplicates += duplicate
                bad_unit = (
                    q.unit != spec.unit
                    or any(g.unit != spec.inputs[k].unit for k, g in q.givens.items())
                    or any(
                        not v.endswith(" " + display_unit(spec.unit))
                        for v in q.options.values()
                        if spec.unit
                    )
                )
                units += bad_unit
                if not (duplicate or bad_unit) and engine.validate_question(q):
                    correct += 1
                else:
                    failures.append(
                        f"- {key} seed {index * 100000 + seed} validation failed, duplicate={duplicate}, units={bad_unit}"
                    )
            except (ArithmeticError, ValueError, RuntimeError) as e:
                failures.append(
                    f"- {key} seed {index * 100000 + seed} validation {e!r}"
                )
        generated = samples - failed
        counts = Counter(vars(stats))
        counts.update(labels)
        counts.update(
            inputs=len(combinations),
            repeats=generated - len(combinations),
            stems=len(stems),
            variants=len(variants),
            problems=len(problems),
        )
        quality["distinct"] += len(problems)
        combined.update(counts)
        diversity_row(key, counts)
        for name, v in spec.inputs.items():
            domain = v.choices or (v.low, v.high)
            kind = "Choices" if v.choices else "Bounds"
            hits = seen[name]
            details = ", ".join(f"{x} ({hits[x]})" for x in domain)
            missing = ", ".join(str(x) for x in domain if not hits[x]) or "None"
            coverage.append(
                f"| {key} | {name} | {kind} | {len(hits)} | {details} | {missing} |"
            )
        metrics = [
            generated,
            correct,
            generated - correct,
            duplicates,
            units,
            failed,
            elapsed,
        ]
        row(key, *metrics)
        print(lines[-1], flush=True)
        totals = [a + b for a, b in zip(totals, metrics, strict=True)]
    row("Overall", *totals)
    print(lines[-1])
    diversity_row("Overall", combined)
    lines += [
        "",
        f"Distinct mathematical problems {quality['distinct']} ({100 * quality['distinct'] / max(1, totals[0]):.2f}%). Repeats {totals[0] - quality['distinct']}. Zero input {quality['zero input']}. Zero answer {quality['zero answer']}. Trivial {quality['trivial']}. Integer endpoint hits (questions) {quality['boundary']}.",
        f"Zero input rate {quality['zero input'] * 100 / max(1, totals[0]):.2f}%. Zero answer rate {quality['zero answer'] * 100 / max(1, totals[0]):.2f}%. Trivial rate {quality['trivial'] * 100 / max(1, totals[0]):.2f}%. Integer boundary rate {quality['boundary'] * 100 / max(1, totals[0]):.2f}%.",
        "",
        *diversity,
        "",
        "Retries are extra draws after the first. Invalid draws violate input constraints. Collisions count individual candidates matching a previously displayed value after rounding, including the answer. Invalid candidates are undefined, complex or nonfinite. Only an exhausted pool needs a new draw for distractor reasons.",
        "",
        *coverage,
        "",
        *probes,
        "",
        "## Failing seeds",
        "",
        *(failures or ["None."]),
        "",
        "## Scope",
        "",
        "The suite checks inverse identities or separate reference calculations and displayed options. Samples may repeat inputs. No source line coverage measurement or textbook verification. Review references and question wording with a teacher before publication.",
    ]
    Path(__file__).resolve().parents[1].joinpath(
        "docs/track_b/TEST_REPORT.md"
    ).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return bool(failures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=int, default=1000)
    args = parser.parse_args()
    if args.samples < 1:
        parser.error("samples must be positive")
    raise SystemExit(evaluate(args.samples))
