# Track B integration

The engine lives in `app/tracks/track_b`. Run scripts and tests from the repository root using the shared lockfile.

## Status

Wired in: `app.answer.answer` calls `solve_numerical_question` first, for every question, and maps the result onto `AnswerResult` (`track="B"`, `method="computed"`, `label="computed"`). The solver itself is the triage step: the keyword guard alone recognised only 57 of the 150 supported examples in typed.json. The notes below are the original proposal.

## Proposed dispatch for Pavan

There is no shared router in this checkout. The existing scripts/ask.py, recall.py, services and numerical guard remain unchanged. To try typed solving today use scripts/ask_numerical.py. In the future shared entry point, dispatch before creating retrieval, database or model clients.

```python
from app.tracks.numerical import is_numerical_question
from app.tracks.track_b.solver import solve_numerical_question

def dispatch(question, options, subject, *, numerical, theory):
    if numerical or is_numerical_question(question, options):
        return solve_numerical_question(question, options, subject)
    return theory(question, options, subject)
```

Here numerical is an explicit practice intent. The guard is heuristic and can miss abbreviated calculations. Before enabling automatic free-text routing, add a conservative triage step for quantities, ambiguous calculations and mixed requests. Route confirmed theory only to the existing cited Track A path. Every Track B status is terminal. Show the reason for a refusal and allow the student to clarify. Never pass arithmetic failures to a language model. No model extractor is enabled. A future extractor may propose evidence spans, units and a registered target only. Reparse spans, check coverage and reject conflicts before calling the deterministic engine.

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
