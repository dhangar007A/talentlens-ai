"""Terminal interface: run the agent, answer its questions, print (and optionally save) the brief.

uv run python -m scout.cli "Data Analyst, Bangalore"
uv run python -m scout.cli "Engineer, Texas" --answer "Software engineer" --answer "Austin"
"""

import argparse
import logging
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.types import Command

from scout.checkpoint import make_checkpointer
from scout.config import PROJECT_ROOT, get_settings
from scout.context import build_context
from scout.graph.builder import build_graph


def main() -> None:
    parser = argparse.ArgumentParser(description="Talent Market Scout Agent")
    parser.add_argument("request", help='Hiring request, e.g. "Data Analyst, Bangalore"')
    parser.add_argument(
        "--answer",
        action="append",
        default=[],
        help="Pre-supplied answer to clarifying questions, used in order (repeatable).",
    )
    parser.add_argument(
        "--save",
        type=Path,
        help="Folder for brief.json, brief.md, transcript.md (default runs/<thread>)",
    )
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING)
    get_settings()

    run(args.request, scripted_answers=list(args.answer), save_dir=args.save)


def run(request: str, *, scripted_answers: list[str], save_dir: Path | None) -> dict:
    graph = build_graph(checkpointer=make_checkpointer())
    context = build_context()
    thread_id = uuid.uuid4().hex[:12]
    config = {"configurable": {"thread_id": thread_id}}
    transcript = [f'# Transcript\n\n- Request: "{request}"\n- Thread: {thread_id}\n']

    print(f"\nRequest: {request}  (thread {thread_id})\n")
    graph_input: Any = {"raw_request": request}
    while True:
        pending = None
        for update in graph.stream(graph_input, config, context=context, stream_mode="updates"):
            for node, data in update.items():
                if node == "__interrupt__":
                    pending = data[0].value
                    continue
                line = f"[{node}] {describe(node, data or {})}"
                print(line)
                transcript.append(f"- {line}")
        if pending is None:
            break
        answers = ask(pending, scripted_answers)
        transcript.append(_format_interrupt(pending, answers))
        graph_input = Command(resume={"answers": answers})

    state = graph.get_state(config).values
    markdown = state.get("brief_markdown") or "(no brief produced)"
    print("\n" + markdown)

    out = save_dir or PROJECT_ROOT / "runs" / thread_id
    out.mkdir(parents=True, exist_ok=True)
    transcript.append(f"\nCompleted {datetime.now(UTC).isoformat(timespec='seconds')}\n")
    (out / "brief.md").write_text(markdown, encoding="utf-8")
    if state.get("brief") is not None:
        (out / "brief.json").write_text(state["brief"].model_dump_json(indent=2), encoding="utf-8")
    (out / "transcript.md").write_text("\n".join(transcript), encoding="utf-8")
    print(f"\nSaved brief.md, brief.json and transcript.md to {out}")
    return state


def ask(payload: dict, scripted_answers: list[str]) -> dict[str, str]:
    """Show an interrupt to the user and collect one answer per question."""
    print(f"\nThe agent needs clarification (round {payload['round']}):")
    for ambiguity in payload.get("ambiguities", []):
        print(f"  - {ambiguity}")
    answers: dict[str, str] = {}
    for q in payload["questions"]:
        print(f"\n  {q['question']}")
        for i, option in enumerate(q.get("options", []), 1):
            print(f"    {i}. {option}")
        if scripted_answers:
            answer = scripted_answers.pop(0)
            print(f"  > {answer}  (scripted)")
        else:
            answer = input("  > ").strip()
        if answer.isdigit() and 1 <= int(answer) <= len(q.get("options", [])):
            answer = q["options"][int(answer) - 1]
        answers[q["id"]] = answer
    print()
    return answers


def describe(node: str, update: dict) -> str:
    """One-line progress summary of a node's state update."""
    if node == "intake":
        request, assessment = update.get("request"), update.get("assessment")
        if request is None or assessment is None:
            return "could not parse the request"
        status = "clear" if assessment.is_clear else f"{len(assessment.questions)} question(s)"
        return f"role='{request.role}', location='{request.location}' ({request.country_code}) -> {status}"
    if node == "clarify":
        return f"answers recorded (round {update.get('clarify_rounds')})"
    if node == "plan_search":
        plan = update["search_plan"]
        return (
            f"variants={plan.title_variants}, where='{plan.where}', "
            f"{plan.max_days_old} days, target {plan.target_postings}"
        )
    if node == "fetch_agent":
        last = update.get("messages", [None])[-1]
        if isinstance(last, AIMessage) and last.tool_calls:
            calls = ", ".join(f"{c['name']}({c['args']})" for c in last.tool_calls)
            return f"calling {calls}"
        return "done searching"
    if node == "tools":
        return " | ".join(
            str(m.content) for m in update.get("messages", []) if isinstance(m, ToolMessage)
        )
    if node == "collect_postings":
        return f"{len(update.get('postings', []))} title-matched postings returned (deduplicated into state)"
    if node == "broaden_search":
        return (update.get("search_adjustments") or ["broadened"])[-1]
    if node == "prepare_analysis":
        baseline = update.get("market_baseline")
        total = baseline.total_count if baseline else "unavailable"
        return f"baseline all-jobs ads in location: {total}"
    if node == "analyse_batch":
        result = update["batch_results"][0]
        if result.error:
            return f"batch {result.batch_index} failed ({result.error})"
        relevant = sum(e.is_relevant for e in result.extractions)
        return (
            f"batch {result.batch_index}: {len(result.extractions)}/{len(result.posting_ids)} "
            f"extracted, {relevant} relevant"
        )
    if node == "merge_analysis":
        stats = update["stats"]
        return (
            f"{stats.demand.relevant_postings} relevant postings, "
            f"{stats.salary.disclosed} disclosed salaries, {stats.skills.distinct_skills} skills; "
            f"outlook {update['evidence'].outlook.rating} (score {update['evidence'].outlook.score})"
        )
    if node == "write_brief":
        return "wording drafted" if update.get("brief_draft") else "LLM failed, template wording"
    if node == "finalize":
        replaced = [w for w in update.get("warnings", []) if "template sentence" in w]
        return f"brief assembled; {len(replaced)} LLM sentence(s) replaced by templates"
    return "done"


def _format_interrupt(payload: dict, answers: dict[str, str]) -> str:
    lines = [f"\n## Clarification round {payload['round']}\n"]
    for q in payload["questions"]:
        lines.append(f"- **Q:** {q['question']}")
        if q.get("options"):
            lines.append(f"  - Options: {', '.join(q['options'])}")
        lines.append(f"  - **A:** {answers.get(q['id'], '')}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
