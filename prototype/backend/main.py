from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, Set

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .sync_scheduler import LookAheadSyncScheduler

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI(
    title="Otonom Klasik Müzik Orkestrası — Canlı Senkron Prototipi",
    description="JaCaMo (BDI + CArtAgO + Moise+) + Look-Ahead Measure Buffering + Priority Queue Ses Motoru",
    version="1.1.0",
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
