"""intake: parse the request with the LLM and assess whether it is clear enough to research."""

import logging

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.runtime import Runtime

from scout.config import ADZUNA_COUNTRIES, MAX_CLARIFY_ROUNDS
from scout.context import ScoutContext, resolve_context
from scout.prompts import intake as prompt
from scout.schemas import ClarifyingQuestion, HiringRequest, IntakeAssessment, IntakeResult
from scout.state import ScoutState

logger = logging.getLogger(__name__)


def intake(state: ScoutState, runtime: Runtime[ScoutContext]) -> dict:
    """Parse role/location/details and decide if clarification is needed (router #1 reads it)."""
    ctx = resolve_context(runtime.context)
    rounds_remaining = MAX_CLARIFY_ROUNDS - state.get("clarify_rounds", 0)
    messages = [
        SystemMessage(prompt.SYSTEM),
        HumanMessage(
            prompt.build_user_message(
                state["raw_request"], state.get("clarifications", []), rounds_remaining
            )
        ),
    ]
    try:
        result: IntakeResult = ctx.llm.structured(IntakeResult).invoke(messages)
    except Exception as e:
        logger.exception("intake LLM call failed")
        return {
            "request": None,
            "assessment": None,
            "warnings": [f"intake: could not parse the request ({type(e).__name__})"],
        }
    request, assessment = apply_guards(result.request, result.assessment, rounds_remaining)
    return {"request": request, "assessment": assessment}


def apply_guards(
    request: HiringRequest, assessment: IntakeAssessment, rounds_remaining: int
) -> tuple[HiringRequest, IntakeAssessment]:
    """Deterministic checks that override the LLM where the rules are hard facts."""
    request = request.model_copy()
    assessment = assessment.model_copy(deep=True)

    if request.country_code not in ADZUNA_COUNTRIES:
        request.country_code = None
    missing = [
        name
        for name, ok in (
            ("role", bool(request.role.strip())),
            ("location", bool(request.location.strip())),
            ("supported country", request.country_code is not None),
        )
        if not ok
    ]
    if missing and rounds_remaining > 0:
        assessment.is_clear = False
        if not assessment.questions:
            assessment.questions = [
                ClarifyingQuestion(
                    id="q1",
                    question=f"Could you tell me the {' and '.join(missing)} for this search? "
                    f"Supported countries: {', '.join(sorted(ADZUNA_COUNTRIES))}.",
                    options=[],
                )
            ]

    if not assessment.is_clear and not assessment.questions:
        # Nothing to ask: proceed rather than pause with an empty question list.
        assessment.is_clear = True
    if assessment.is_clear:
        assessment.questions = []
    assessment.questions = assessment.questions[:3]

    if request.currency is None and request.country_code:
        request.currency = ADZUNA_COUNTRIES[request.country_code]
        note = f"Currency: {request.currency} (local currency for {request.country_code.upper()})"
        if not any(a.lower().startswith("currency") for a in assessment.assumptions):
            assessment.assumptions.append(note)
    return request, assessment
