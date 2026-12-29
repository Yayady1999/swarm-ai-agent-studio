from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.api import agents, analytics, approvals, arena, auth, memory, plugins, providers, tasks, workflows
from app.api.deps import enforce_rate_limit
from app.core.config import get_settings
from app.core.database import init_db
from app.core.security import decode_access_token
from app.orchestration.event_bus import event_bus


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_settings()
    await init_db()
    yield


settings = get_settings()
app = FastAPI(
    title="SWARM — AI Agent Orchestration Studio API",
    description="Extensible multi-provider AI agent orchestration backend with MCP plugins, persistent memory, Model Arena, DAG workflows, and real-time WebSocket execution streaming.",
    version="1.0.0",
    lifespan=lifespan,
    dependencies=[Depends(enforce_rate_limit)],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register REST routers
app.include_router(auth.router)
app.include_router(providers.router)
app.include_router(plugins.router)
app.include_router(agents.router)
app.include_router(tasks.router)
app.include_router(workflows.router)
app.include_router(arena.router)
app.include_router(memory.router)
app.include_router(approvals.router)
app.include_router(analytics.router)


@app.get("/health", tags=["system"])
async def health() -> dict:
    return {
        "status": "ok",
        "service": "swarm-api",
        "version": "1.0.0",
        "env": settings.app_env,
        "database_dialect": settings.database_url.split("://")[0],
        "redis_configured": bool(settings.redis_url),
    }


@app.websocket("/ws/tasks/{task_id}")
async def ws_task_stream(websocket: WebSocket, task_id: str, token: str = Query(default="")) -> None:
    payload = decode_access_token(token)
    if not payload or not payload.get("sub"):
        await websocket.close(code=4401)
        return
    await websocket.accept()
    await event_bus.subscribe_task(task_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await event_bus.unsubscribe_task(task_id, websocket)


@app.websocket("/ws/events")
async def ws_global_stream(websocket: WebSocket, token: str = Query(default="")) -> None:
    payload = decode_access_token(token)
    if not payload or not payload.get("sub"):
        await websocket.close(code=4401)
        return
    user_id = str(payload["sub"])
    await websocket.accept()
    await event_bus.subscribe_user(user_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await event_bus.unsubscribe_user(user_id, websocket)
