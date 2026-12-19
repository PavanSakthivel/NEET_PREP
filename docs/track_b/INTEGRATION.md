# Track B integration

The engine lives in `app/tracks/track_b`. Run scripts and tests from the repository root using the shared lockfile.

## Router boundary

Use list_templates and supports_template for discovery. Accept a template ID and typed givens from an explicit practice flow. solve_template returns a NumericalResult with track="B". solve_supported returns status solved with track="B" both on the envelope and in result, or status unsupported with a reason. Generated questions and their student views carry the same track field. Treat unsupported as terminal for numerical requests. Never send them to an LLM for a guess. Leave free-text requests on the existing guarded path. Later matching needs a unique target quantity, complete units, signed conventions and validated assumptions. Reject ambiguous matches and check supplied options for exactly one equivalent value before assigning a letter.

## Shared result adapter

Keep the full generated question server-side under an opaque attempt ID. Send only q.student() and keep seeds private. Record and lock the student's submitted letter before returning the following teacher feedback. Pass the future shared result class as AnswerResult. The mapping targets the current recall model's fields.

```python
def feedback(q, AnswerResult, computation):
    if not computation.validate_question(q):
        return AnswerResult(covered=False, answer="Unsupported numerical item")
    return AnswerResult(
        covered=True,
        answer="\n".join(q.steps),
        selected_option=q.selected_option,
        citations=[],
        model="track-b",
    )
```

For structured solves use the same result class after submission. The current parent schema has no track field. Keep the route identity in the envelope until the shared schema includes it.

```python
def structured_feedback(payload, AnswerResult):
    if payload.get("status") != "solved" or payload.get("track") != "B":
        return AnswerResult(covered=False, answer="Unsupported numerical item")
    result = payload["result"]
    if result["track"] != "B":
        raise ValueError("Inconsistent route")
    return AnswerResult(
        covered=True,
        answer="\n".join(result["steps"]),
        citations=[],
        model="track-b",
    )
```

For a structured solve without options, omit selected_option. A shared schema should distinguish mathematical coverage from retrieval evidence. Do not invent citations to satisfy retrieval checks. Add integration tests for a correct attempt, wrong attempt, rejected input, unchanged Track A refusals and no LLM calls. No router or HTTP endpoint is installed here.

## Reference verification checklist

- [ ] Match subject, grade, topic and provisional chapter name to the team's original NCERT edition. The kinematics topic may map to Motion in a Straight Line.
- [ ] Check formula, variables, assumptions, units and sign convention against the actual passage.
- [ ] Record edition, stable passage ID, printed page, PDF offset and section where available.
- [ ] Have a reviewer verify the mapping before setting verified and emitting a citation. Keep absent fields null.
- [ ] Recheck after textbook or database updates.
