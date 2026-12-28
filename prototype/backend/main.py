from __future__ import annotations

import json
import math
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .jacamo_bridge import JaCaMoBridge
from .models import (
    JaCaMoConsultLLMRequest,
    JaCaMoHeartbeatRequest,
    JaCaMoMaestroDecisionRequest,
    JaCaMoMusicianDecisionRequest,
)
from .sync_scheduler import LookAheadSyncScheduler

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI(
    title="Autonomous Classical Music Orchestra — JaCaMo + Live Sync",
    description="Real JaCaMo 1.3.1 (Jason, CArtAgO, Moise+) + Python Look-Ahead Measure Buffering + Web Audio Stage",
    version="1.2.1",
)


class RoomConnectionManager:
    """Manages WebSocket clients for one orchestra session/room with Controller/Spectator roles."""

    def __init__(self, room_id: str, shared_jacamo_room: bool = False) -> None:
        self.room_id = room_id
        self.shared_jacamo_room = shared_jacamo_room
        self.active: Set[WebSocket] = set()
        self.order: List[WebSocket] = []
        self.controller_ws: Optional[WebSocket] = None

    async def connect(self, ws: WebSocket) -> str:
        await ws.accept()
        self.active.add(ws)
        self.order.append(ws)
        if not self.shared_jacamo_room or self.controller_ws is None:
            self.controller_ws = ws
            return "controller"
        return "spectator"

    def get_role(self, ws: WebSocket) -> str:
        if not self.shared_jacamo_room:
            return "controller"
        return "controller" if ws is self.controller_ws else "spectator"

    async def disconnect(self, ws: WebSocket) -> bool:
        """Removes ws; promotes next spectator if controller left. Returns True if room is now empty."""
        self.active.discard(ws)
        if ws in self.order:
            self.order.remove(ws)
        if ws is self.controller_ws:
            self.controller_ws = self.order[0] if self.order else None
            if self.controller_ws is not None and self.shared_jacamo_room:
                try:
                    await self.controller_ws.send_text(
                        json.dumps(
                            {
                                "type": "client_role",
                                "role": "controller",
                                "session_id": self.room_id,
                                "message": "Previous controller disconnected — you are now the active Controller.",
                            },
                            ensure_ascii=False,
                        )
                    )
                except Exception:
                    pass
        return len(self.active) == 0

    async def broadcast(self, payload: Dict[str, Any]) -> None:
        if not self.active:
            return
        text = json.dumps(payload, ensure_ascii=False)
        stale: List[WebSocket] = []
        for ws in list(self.active):
            try:
                await ws.send_text(text)
            except Exception:
                stale.append(ws)
        for ws in stale:
            await self.disconnect(ws)


@dataclass
class OrchestraSession:
    session_id: str
    manager: RoomConnectionManager
    scheduler: LookAheadSyncScheduler
    is_jacamo_room: bool = False
    created_at: float = field(default_factory=time.monotonic)


class SessionHub:
    """
    Hybrid Session / Spectator Hub ([SYNC-03]):
      - When JaCaMo 1.3.1 JVM is connected: routes clients to the shared JaCaMo room with
        1 active Controller + N read-only Spectators (auto-promoted if Controller leaves).
      - When JaCaMo JVM is NOT connected (Python MAS mode): isolates each tab/session_id
        with its own independent LookAheadSyncScheduler instance.
    """

    def __init__(self) -> None:
        self.jacamo_bridge = JaCaMoBridge()
        jacamo_mgr = RoomConnectionManager(room_id="jacamo_main", shared_jacamo_room=True)
        jacamo_sched = LookAheadSyncScheduler(
            broadcast=jacamo_mgr.broadcast,
            jacamo_bridge=self.jacamo_bridge,
            allow_jacamo=True,
        )
        self.jacamo_session = OrchestraSession(
            session_id="jacamo_main",
            manager=jacamo_mgr,
            scheduler=jacamo_sched,
            is_jacamo_room=True,
        )
        self.python_sessions: Dict[str, OrchestraSession] = {}

    def get_or_create_session(self, requested_session_id: Optional[str]) -> OrchestraSession:
        # When live JaCaMo JVM is connected (or strict --require-jacamo is active), use the shared JaCaMo room
        if self.jacamo_bridge.is_connected or self.jacamo_session.scheduler.require_jacamo:
            return self.jacamo_session

        sid = (requested_session_id or "").strip()
        if sid and sid in self.python_sessions:
            return self.python_sessions[sid]

        if not sid or sid == "jacamo_main":
            sid = f"py-{uuid.uuid4().hex[:8]}"

        mgr = RoomConnectionManager(room_id=sid, shared_jacamo_room=False)
        sched = LookAheadSyncScheduler(
            broadcast=mgr.broadcast,
            jacamo_bridge=self.jacamo_bridge,
            allow_jacamo=False,
            require_jacamo=False,
        )
        sess = OrchestraSession(session_id=sid, manager=mgr, scheduler=sched, is_jacamo_room=False)
        self.python_sessions[sid] = sess
        return sess

    async def cleanup_if_empty(self, sess: OrchestraSession) -> None:
        if len(sess.manager.active) > 0:
            return
        if sess.scheduler.running:
            await sess.scheduler.stop()
        if not sess.is_jacamo_room:
            await sess.scheduler.llm.aclose()
            self.python_sessions.pop(sess.session_id, None)

    async def broadcast_jacamo_status(self, engine_info: str) -> Dict[str, Any]:
        res = await self.jacamo_session.scheduler.handle_jacamo_heartbeat(engine_info)
        # Also inform any open Python sessions that JaCaMo JVM came online (refresh to join live JVM room)
        if res.get("engine_mode") == "jacamo_jvm":
            for sess in list(self.python_sessions.values()):
                if not sess.scheduler.running:
                    await sess.manager.broadcast({
                        "type": "engine_status",
                        "engine_mode": "jacamo_jvm",
                        "jacamo_connected": True,
                        "jacamo_info": self.jacamo_bridge.engine_info,
                    })
        return res


hub = SessionHub()
# Backwards-compatible aliases referencing the primary JaCaMo/default session
manager = hub.jacamo_session.manager
scheduler = hub.jacamo_session.scheduler

MUTATING_ACTIONS: Set[str] = {
    "start",
    "stop",
    "pause",
    "resume",
    "set_bpm",
    "set_latency",
    "set_ollama",
    "agent_fault",
    "maestro_fault",
    "heal_all",
    "violin1_fault",
    "auto_chaos_m12",
    "directive",
}


def _parse_finite_float(val: Any) -> float:
    if val is None or isinstance(val, bool):
        raise ValueError("Expected finite float value")
    num = float(val)
    if not math.isfinite(num):
        raise ValueError("Expected finite float value")
    return num


def _parse_int(val: Any) -> int:
    if val is None or isinstance(val, bool):
        raise ValueError("Expected integer value")
    if isinstance(val, float) and not val.is_integer():
        raise ValueError("Expected integer value")
    return int(val)


@app.get("/")
async def serve_index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/api/status")
async def api_status(session_id: Optional[str] = None) -> Dict[str, Any]:
    if session_id and session_id in hub.python_sessions:
        status = hub.python_sessions[session_id].scheduler.get_status()
        status["session_id"] = session_id
        status["active_python_sessions"] = len(hub.python_sessions)
        return status
    status = hub.jacamo_session.scheduler.get_status()
    status["session_id"] = hub.jacamo_session.session_id
    status["active_python_sessions"] = len(hub.python_sessions)
    status["jacamo_room_clients"] = len(hub.jacamo_session.manager.active)
    return status


# ==================== REAL JACAMO 1.3.1 JVM BRIDGE ENDPOINTS (Pydantic v2 Validated) ====================


@app.post("/api/jacamo/heartbeat")
async def jacamo_heartbeat(body: JaCaMoHeartbeatRequest) -> Dict[str, Any]:
    return await hub.broadcast_jacamo_status(body.engine)


@app.get("/api/jacamo/wait_tick")
async def jacamo_wait_tick(last_seq: int = 0, boot_id: str = "") -> Dict[str, Any]:
    return await hub.jacamo_bridge.wait_for_tick(
        last_seq=last_seq,
        client_boot_id=boot_id,
        timeout_sec=10.0,
    )


@app.post("/api/jacamo/maestro_decision")
async def jacamo_maestro_decision(body: JaCaMoMaestroDecisionRequest) -> Dict[str, Any]:
    hub.jacamo_bridge.submit_maestro_decision(body.model_dump())
    return {"ok": True}


@app.post("/api/jacamo/consult_llm")
async def jacamo_consult_llm(body: JaCaMoConsultLLMRequest) -> Dict[str, Any]:
    return await hub.jacamo_session.scheduler.consult_llm_for_jacamo(body.model_dump())


@app.post("/api/jacamo/musician_decision")
async def jacamo_musician_decision(body: JaCaMoMusicianDecisionRequest) -> Dict[str, Any]:
    return await hub.jacamo_session.scheduler.process_jacamo_musician_decision(body.model_dump())


# ==================== BROWSER LIVE WEBSOCKET ====================


@app.websocket("/ws/orchestra")
async def orchestra_ws(
    ws: WebSocket,
    session_id: Optional[str] = Query(default=None),
) -> None:
    sess = hub.get_or_create_session(session_id)
    role = await sess.manager.connect(ws)
    try:
        snapshot = sess.scheduler.get_status()
        snapshot["session_id"] = sess.session_id
        snapshot["client_role"] = role
        snapshot["spectator_count"] = max(0, len(sess.manager.active) - 1) if sess.is_jacamo_room else 0
        await ws.send_text(json.dumps(snapshot, ensure_ascii=False))

        # Mid-stream join / reconnect sync ([SYNC-05])
        if sess.scheduler.running:
            sync_payload = sess.scheduler.get_mid_stream_sync_payload()
            if sync_payload:
                sync_payload["session_id"] = sess.session_id
                sync_payload["client_role"] = role
                await ws.send_text(json.dumps(sync_payload, ensure_ascii=False))

        while True:
            raw = await ws.receive_text()
            action = ""
            try:
                msg = json.loads(raw)
                if not isinstance(msg, dict):
                    raise TypeError("WebSocket message must be a JSON object")
                action = str(msg.get("action", ""))

                # Enforce read-only Spectator mode in shared JaCaMo room
                current_role = sess.manager.get_role(ws)
                if action in MUTATING_ACTIONS and current_role != "controller":
                    await ws.send_text(
                        json.dumps(
                            {
                                "type": "control_ack",
                                "action": action,
                                "rejected": True,
                                "message": "Read-only Spectator mode: another tab currently controls the live JaCaMo JVM session.",
                            },
                            ensure_ascii=False,
                        )
                    )
                    continue

                if action == "start":
                    bpm = msg.get("bpm")
                    await sess.scheduler.start(bpm=_parse_finite_float(bpm) if bpm is not None else None)
                elif action == "stop":
                    await sess.scheduler.stop()
                elif action == "pause":
                    await sess.scheduler.pause(reason=str(msg.get("reason", "Paused by client.")))
                elif action == "resume":
                    await sess.scheduler.resume()
                elif action == "request_sync":
                    sync_payload = sess.scheduler.get_mid_stream_sync_payload()
                    if sync_payload:
                        sync_payload["session_id"] = sess.session_id
                        sync_payload["client_role"] = current_role
                        await ws.send_text(json.dumps(sync_payload, ensure_ascii=False))
                elif action == "set_bpm":
                    await sess.scheduler.set_bpm(_parse_finite_float(msg.get("bpm", 72)))
                elif action in ("set_latency", "set_ollama"):
                    lat = msg.get("latency_ms")
                    await sess.scheduler.set_latency(
                        latency_ms=_parse_int(lat) if lat is not None else None,
                        use_ollama=msg.get("use_ollama"),
                        ollama_model=msg.get("ollama_model"),
                    )
                elif action == "agent_fault":
                    await sess.scheduler.inject_agent_fault(
                        agent=str(msg.get("agent", "")),
                        enabled=bool(msg.get("enabled", True)),
                    )
                elif action == "maestro_fault":
                    await sess.scheduler.inject_maestro_fault(enabled=bool(msg.get("enabled", True)))
                elif action == "heal_all":
                    await sess.scheduler.heal_all_faults()
                elif action == "violin1_fault":
                    await sess.scheduler.inject_agent_fault("violin_1", bool(msg.get("enabled", True)))
                elif action == "auto_chaos_m12":
                    await sess.scheduler.set_auto_chaos_m12(bool(msg.get("enabled", False)))
                elif action == "directive":
                    await sess.scheduler.trigger_directive(str(msg.get("directive", "crescendo")))
                elif action == "clock_ping":
                    await ws.send_text(
                        json.dumps(
                            {
                                "type": "clock_pong",
                                "client_ts": msg.get("client_ts"),
                                "server_elapsed_ms": sess.scheduler.get_status()["elapsed_ms"],
                                "engine_mode": sess.scheduler.engine_mode,
                                "jacamo_connected": sess.scheduler.allow_jacamo and sess.scheduler.jacamo_bridge.is_connected,
                                "paused": sess.scheduler.paused,
                                "client_role": current_role,
                                "server_wall_ms": round(time.time() * 1000.0, 2),
                            }
                        )
                    )
            except (json.JSONDecodeError, ValueError, TypeError, KeyError):
                await ws.send_text(
                    json.dumps(
                        {
                            "type": "control_ack",
                            "action": action,
                            "rejected": True,
                            "message": "Invalid command payload",
                        },
                        ensure_ascii=False,
                    )
                )
                continue
    except WebSocketDisconnect:
        await sess.manager.disconnect(ws)
        await hub.cleanup_if_empty(sess)
    except Exception:
        await sess.manager.disconnect(ws)
        await hub.cleanup_if_empty(sess)


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
