"""analyse_batch (parallel Send worker) and merge_analysis (deterministic fan-in: stats + evidence)."""

import logging
from datetime import UTC, datetime
from typing import TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.runtime import Runtime

from scout.analysis.demand import compute_demand, compute_signals
from scout.analysis.insights import build_evidence
from scout.analysis.salary import compute_salary
from scout.analysis.skills import compute_skills
from scout.config import ADZUNA_COUNTRIES
from scout.context import ScoutContext, resolve_context
from scout.prompts import analyse as prompt
from scout.schemas import HiringRequest, Posting
from scout.schemas.analysis import BatchExtraction, BatchResult, MarketStats, PostingExtraction
from scout.state import ScoutState

logger = logging.getLogger(__name__)


class BatchInput(TypedDict):
    """Private input of one analyse_batch worker, sent by routing.fan_out_batches."""

    batch: list[Posting]
    batch_index: int
    request: HiringRequest


def analyse_batch(state: BatchInput, runtime: Runtime[ScoutContext]) -> dict:
    ctx = resolve_context(runtime.context)
    batch = state["batch"]
    ids = [p.id for p in batch]
    try:
        result: BatchExtraction = ctx.llm.structured(BatchExtraction).invoke(
            [
                SystemMessage(prompt.SYSTEM),
                HumanMessage(prompt.build_user_message(state["request"], batch)),
            ]
        )
    except Exception as e:
        logger.exception("analyse_batch %s failed", state["batch_index"])
        return {
            "batch_results": [
                BatchResult(
                    batch_index=state["batch_index"],
                    posting_ids=ids,
                    extractions=[],
                    error=type(e).__name__,
                )
            ]
        }

    # Keep only extractions for postings in this batch, one per id (the model may repeat or invent).
    wanted = set(ids)
    extractions: dict[str, PostingExtraction] = {}
    for e in result.extractions:
        if e.posting_id in wanted and e.posting_id not in extractions:
            extractions[e.posting_id] = e
    return {
        "batch_results": [
            BatchResult(
                batch_index=state["batch_index"],
                posting_ids=ids,
                extractions=list(extractions.values()),
            )
        ]
    }


def merge_analysis(state: ScoutState) -> dict:
    """Combine batch extractions and compute every statistic in code (DECISIONS D3)."""
    postings = state.get("postings", [])
    request = state["request"]
    plan = state["search_plan"]
    fetch_log = state.get("fetch_log", [])
    currency = ADZUNA_COUNTRIES[plan.country_code]

    extractions: dict[str, PostingExtraction] = {}
    failed_batches = 0
    for result in state.get("batch_results", []):
        if result.error:
            failed_batches += 1
        for e in result.extractions:
            extractions[e.posting_id] = e

    # Unanalysed postings (failed batch / missing id) passed the title filter, so keep them.
    relevant = [
        p for p in postings if extractions.get(p.id) is None or extractions[p.id].is_relevant
    ]
    excluded = len(postings) - len(relevant)
    relevant_extractions = [extractions[p.id] for p in relevant if p.id in extractions]

    demand = compute_demand(
        relevant,
        extractions,
        excluded_irrelevant=excluded,
        fetch_log=fetch_log,
        date_window_days=plan.max_days_old,
        now=datetime.now(UTC),
    )
    salary = compute_salary(relevant, currency)
    skills = compute_skills(relevant_extractions, role=request.role)
    signals = compute_signals(demand, fetch_log, state.get("market_baseline"))

    notes: list[str] = []
    if failed_batches:
        notes.append(
            f"{failed_batches} analysis batch(es) failed; their postings count toward volume "
            "and pay but not skills."
        )
    missing = len(relevant) - len(relevant_extractions)
    if missing and not failed_batches:
        notes.append(f"{missing} postings were not returned by the extraction step.")
    if request.currency and request.currency != currency:
        notes.append(
            f"Requested currency {request.currency} not applied: figures are in {currency} as "
            "published (no FX conversion)."
        )
    notes.append("Skills come from 500-character description snippets, so they under-count.")

    stats = MarketStats(
        computed_at=datetime.now(UTC),
        demand=demand,
        salary=salary,
        skills=skills,
        signals=signals,
        data_notes=notes,
    )
    evidence = build_evidence(stats, relevant, request.role, plan.where)
    return {"stats": stats, "evidence": evidence}
