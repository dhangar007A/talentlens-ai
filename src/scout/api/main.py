"""FastAPI app: run/resume the graph, serve the built frontend, optional demo access code."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from langgraph.types import Command
from starlette.middleware.base import BaseHTTPMiddleware

from scout.api.models import (
    GraphResponse,
    HealthResponse,
    PreferencesBody,
    ResumeBody,
    RunResponse,
    StartRunBody,
)
from scout.checkpoint import make_checkpointer, make_store
from scout.config import MAX_RUNS_PER_IP_PER_DAY, PROJECT_ROOT, Settings, get_settings
from scout.context import ScoutContext, build_context
from scout.graph.builder import build_graph
from scout.graph.nodes.preferences import PREFS_KEY, prefs_namespace
from scout.render.pdf import render_pdf
from scout.schemas.brief import MarketBrief
from scout.schemas.preferences import UserPreferences

logger = logging.getLogger(__name__)

ContextFactory = Callable[..., ScoutContext]


@dataclass
class Session:
    thread_id: str
    status: str = "running"
    progress: list[str] = field(default_factory=list)
    interrupt: dict | None = None
    brief: Any = None
    brief_markdown: str | None = None
    error: str | None = None
    context: ScoutContext | None = None
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))


def create_app(
    *,
    graph: Any | None = None,
    store: Any | None = None,
    context_factory: ContextFactory | None = None,
    settings: Settings | None = None,
) -> FastAPI:
    checkpointer = make_checkpointer()
    store = store if store is not None else make_store()
    graph = graph or build_graph(checkpointer=checkpointer, store=store)
    context_factory = context_factory or (
        lambda review_plan=False, user_id="anonymous": build_context(
            settings, review_plan=review_plan, user_id=user_id
        )
    )
    sessions: dict[str, Session] = {}
    ip_counts: dict[str, tuple[date, int]] = {}
    pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="scout-run")

    app = FastAPI(title="Talent Market Scout", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(AccessCodeMiddleware, settings_loader=lambda: settings or _try_settings())

    def snapshot(session: Session) -> RunResponse:
        return RunResponse(
            thread_id=session.thread_id,
            status=session.status,  # type: ignore[arg-type]
            interrupt=session.interrupt,
            brief=session.brief,
            brief_markdown=session.brief_markdown,
            progress=list(session.progress),
            error=session.error,
        )

    def require_session(thread_id: str) -> Session:
        session = sessions.get(thread_id)
        if session is None:
            raise HTTPException(404, "Unknown thread_id")
        return session

    def check_ip_cap(request: Request) -> None:
        ip = request.client.host if request.client else "unknown"
        today = date.today()
        last_day, count = ip_counts.get(ip, (today, 0))
        if last_day != today:
            count = 0
        if count >= MAX_RUNS_PER_IP_PER_DAY:
            raise HTTPException(
                429, f"Daily demo cap of {MAX_RUNS_PER_IP_PER_DAY} runs per IP reached"
            )
        ip_counts[ip] = (today, count + 1)

    def step(session: Session, payload: Any) -> None:
        config = {"configurable": {"thread_id": session.thread_id}}
        session.status = "running"
        session.interrupt = None
        session.error = None
        session.updated_at = datetime.now(UTC)
        try:
            for update in graph.stream(
                payload, config, context=session.context, stream_mode="updates"
            ):
                for node, data in update.items():
                    if node == "__interrupt__":
                        first = data[0] if isinstance(data, (list, tuple)) else data
                        session.interrupt = getattr(first, "value", first)
                    else:
                        session.progress.append(node)
            if session.interrupt:
                session.status = "interrupted"
            else:
                values = graph.get_state(config).values
                session.brief = values.get("brief")
                session.brief_markdown = values.get("brief_markdown")
                session.status = "completed"
        except Exception as e:
            logger.exception("run %s failed", session.thread_id)
            session.status = "failed"
            session.error = f"{type(e).__name__}: {e}"
        session.updated_at = datetime.now(UTC)

    @app.get("/api/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(ok=True)

    @app.get("/api/graph", response_model=GraphResponse)
    def mermaid() -> GraphResponse:
        return GraphResponse(mermaid=graph.get_graph().draw_mermaid())

    @app.post("/api/runs", response_model=RunResponse)
    async def start_run(body: StartRunBody, request: Request) -> RunResponse:
        check_ip_cap(request)
        thread_id = uuid.uuid4().hex[:12]
        session = Session(
            thread_id=thread_id,
            context=context_factory(review_plan=body.review_plan, user_id=body.user_id),
        )
        sessions[thread_id] = session
        await asyncio.get_event_loop().run_in_executor(
            pool, step, session, {"raw_request": body.request}
        )
        return snapshot(session)

    @app.post("/api/runs/{thread_id}/resume", response_model=RunResponse)
    async def resume_run(thread_id: str, body: ResumeBody) -> RunResponse:
        session = require_session(thread_id)
        if session.status != "interrupted":
            raise HTTPException(409, f"Run is {session.status}, not waiting for a resume")
        await asyncio.get_event_loop().run_in_executor(
            pool, step, session, Command(resume=body.resume)
        )
        return snapshot(session)

    @app.get("/api/runs/{thread_id}", response_model=RunResponse)
    def get_run(thread_id: str) -> RunResponse:
        return snapshot(require_session(thread_id))

    @app.get("/api/runs/{thread_id}/brief.pdf")
    def download_brief_pdf(thread_id: str) -> Response:
        session = require_session(thread_id)
        brief = session.brief
        if brief is None:
            raise HTTPException(404, "No brief has been produced for this run yet")
        if not isinstance(brief, MarketBrief):
            brief = MarketBrief.model_validate(brief)
        slug = "".join(c if c.isalnum() else "_" for c in f"{brief.role}_{brief.location}")[:60]
        return Response(
            content=render_pdf(brief),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{slug}.pdf"'},
        )

    @app.get("/api/runs/{thread_id}/events")
    async def events(thread_id: str) -> StreamingResponse:
        require_session(thread_id)

        async def gen():
            seen = 0
            while True:
                session = require_session(thread_id)
                while seen < len(session.progress):
                    yield f"data: {session.progress[seen]}\n\n"
                    seen += 1
                if session.status != "running":
                    yield f"event: done\ndata: {session.status}\n\n"
                    break
                await asyncio.sleep(0.25)

        return StreamingResponse(gen(), media_type="text/event-stream")

    @app.get("/api/preferences/{user_id}")
    def get_preferences(user_id: str) -> dict:
        item = store.get(prefs_namespace(user_id), PREFS_KEY)
        prefs = UserPreferences.model_validate(item.value) if item else UserPreferences()
        return prefs.model_dump()

    @app.put("/api/preferences/{user_id}")
    def put_preferences(user_id: str, body: PreferencesBody) -> dict:
        store.put(prefs_namespace(user_id), PREFS_KEY, body.model_dump())
        return body.model_dump()

    dist = PROJECT_ROOT / "frontend" / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="ui")

    return app


class AccessCodeMiddleware(BaseHTTPMiddleware):
    """When DEMO_ACCESS_CODE is set, mutating /api calls must send it (header or JSON body)."""

    def __init__(self, app, settings_loader: Callable[[], Settings | None]) -> None:
        super().__init__(app)
        self._settings_loader = settings_loader

    async def dispatch(self, request: Request, call_next):
        settings = self._settings_loader()
        expected = (settings.demo_access_code if settings else "") or ""
        if expected and request.url.path.startswith("/api/") and request.method in ("POST", "PUT"):
            header = request.headers.get("x-demo-code", "")
            if header != expected:
                return JSONResponse({"detail": "Valid demo access code required"}, status_code=403)
        return await call_next(request)


def _try_settings() -> Settings | None:
    try:
        return get_settings()
    except Exception:
        return None


app = create_app()
