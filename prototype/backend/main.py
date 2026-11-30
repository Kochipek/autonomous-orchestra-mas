from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, Set

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .sync_scheduler import LookAheadSyncScheduler

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI(
    title="Autonomous Classical Music Orchestra — JaCaMo + Live Sync",
    description="Real JaCaMo 1.3.1 (Jason, CArtAgO, Moise+) + Python Look-Ahead Measure Buffering + Web Audio Stage",
    version="1.2.0",
)


class ConnectionManager:
    def __init__(self) -> None:
        self.active: Set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.active.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self.active.discard(ws)

    async def broadcast(self, payload: Dict[str, Any]) -> None:
        if not self.active:
            return
        text = json.dumps(payload, ensure_ascii=False)
        stale = []
        for ws in list(self.active):
            try:
                await ws.send_text(text)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.active.discard(ws)


manager = ConnectionManager()
scheduler = LookAheadSyncScheduler(broadcast=manager.broadcast)


@app.get("/")
async def serve_index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/api/status")
async def api_status() -> Dict[str, Any]:
    return scheduler.get_status()


# ==================== REAL JACAMO 1.3.1 JVM BRIDGE ENDPOINTS ====================


@app.post("/api/jacamo/heartbeat")
async def jacamo_heartbeat(request: Request) -> Dict[str, Any]:
    data = await request.json()
    return await scheduler.handle_jacamo_heartbeat(str(data.get("engine", "JaCaMo 1.3.1 JVM")))


@app.get("/api/jacamo/wait_tick")
async def jacamo_wait_tick(last_seq: int = 0) -> Dict[str, Any]:
    return await scheduler.jacamo_bridge.wait_for_tick(last_seq=last_seq, timeout_sec=10.0)


@app.post("/api/jacamo/maestro_decision")
async def jacamo_maestro_decision(request: Request) -> Dict[str, Any]:
    data = await request.json()
    scheduler.jacamo_bridge.submit_maestro_decision(data)
    return {"ok": True}


@app.post("/api/jacamo/consult_llm")
async def jacamo_consult_llm(request: Request) -> Dict[str, Any]:
    data = await request.json()
    return await scheduler.consult_llm_for_jacamo(data)


@app.post("/api/jacamo/musician_decision")
async def jacamo_musician_decision(request: Request) -> Dict[str, Any]:
    data = await request.json()
    return await scheduler.process_jacamo_musician_decision(data)


# ==================== BROWSER LIVE WEBSOCKET ====================


@app.websocket("/ws/orchestra")
async def orchestra_ws(ws: WebSocket) -> None:
    await manager.connect(ws)
    try:
        await ws.send_text(json.dumps(scheduler.get_status(), ensure_ascii=False))
        while True:
            raw = await ws.receive_text()
            msg = json.loads(raw)
            action = msg.get("action")

            if action == "start":
                bpm = msg.get("bpm")
                await scheduler.start(bpm=float(bpm) if bpm is not None else None)
            elif action == "stop":
                await scheduler.stop()
            elif action == "set_bpm":
                await scheduler.set_bpm(float(msg.get("bpm", 72)))
            elif action == "set_latency":
                await scheduler.set_latency(
                    latency_ms=int(msg.get("latency_ms", 320)),
                    use_ollama=msg.get("use_ollama"),
                )
            elif action == "agent_fault":
                await scheduler.inject_agent_fault(
                    agent=str(msg.get("agent", "")),
                    enabled=bool(msg.get("enabled", True)),
                )
            elif action == "heal_all":
                await scheduler.heal_all_faults()
            elif action == "violin1_fault":
                await scheduler.inject_agent_fault("violin_1", bool(msg.get("enabled", True)))
            elif action == "auto_chaos_m12":
                await scheduler.set_auto_chaos_m12(bool(msg.get("enabled", False)))
            elif action == "directive":
                await scheduler.trigger_directive(str(msg.get("directive", "crescendo")))
            elif action == "clock_ping":
                await ws.send_text(
                    json.dumps(
                        {
                            "type": "clock_pong",
                            "client_ts": msg.get("client_ts"),
                            "server_elapsed_ms": scheduler.get_status()["elapsed_ms"],
                            "engine_mode": scheduler.engine_mode,
                            "jacamo_connected": scheduler.jacamo_bridge.is_connected,
                            "server_wall_ms": round(time.time() * 1000.0, 2),
                        }
                    )
                )
    except WebSocketDisconnect:
        manager.disconnect(ws)
        if not manager.active and scheduler.running:
            await scheduler.stop()
    except Exception:
        manager.disconnect(ws)


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
