"""load_preferences: read remembered country/currency/seniority from the LangGraph Store."""

import logging

from langgraph.runtime import Runtime

from scout.context import ScoutContext, resolve_context
from scout.schemas.preferences import UserPreferences
from scout.state import ScoutState

logger = logging.getLogger(__name__)
PREFS_KEY = "prefs"


def prefs_namespace(user_id: str) -> tuple[str, ...]:
    return ("users", user_id, "preferences")


def load_preferences(state: ScoutState, runtime: Runtime[ScoutContext]) -> dict:
    """Missing or empty store -> empty preferences; the rest of the graph still runs."""
    ctx = resolve_context(runtime.context)
    prefs = UserPreferences()
    store = runtime.store
    if store is not None:
        try:
            item = store.get(prefs_namespace(ctx.user_id), PREFS_KEY)
        except Exception as e:
            logger.warning("could not load preferences: %s", e)
            item = None
        if item is not None:
            prefs = UserPreferences.model_validate(item.value)
    return {"preferences": prefs}


def save_preferences(state: ScoutState, runtime: Runtime[ScoutContext]) -> None:
    """Write the resolved request's country/currency/seniority/location for the next run."""
    request = state.get("request")
    store = runtime.store
    if request is None or store is None:
        return
    ctx = resolve_context(runtime.context)
    prefs = UserPreferences(
        country_code=request.country_code,
        currency=request.currency,
        seniority=request.seniority,
        work_mode=request.work_mode,
        default_where=request.location or None,
    )
    try:
        store.put(prefs_namespace(ctx.user_id), PREFS_KEY, prefs.model_dump())
    except Exception as e:
        logger.warning("could not save preferences: %s", e)
