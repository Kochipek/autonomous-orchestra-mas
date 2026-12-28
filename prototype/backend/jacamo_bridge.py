from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple


class JaCaMoBridge:
    """
    Asynchronous HTTP Long-Poll Bridge between Python FastAPI (LookAheadSyncScheduler)
    and real JaCaMo 1.3.1 JVM (Jason BDI Agents + CArtAgO Artifacts + Moise+ Organisation).
    """

    HEARTBEAT_TTL_SEC = 6.5

    def __init__(self) -> None:
        self.boot_id: str = uuid.uuid4().hex[:12]
        self._last_heartbeat: Optional[float] = None
        self.engine_info: str = "JaCaMo 1.3.1 JVM"

        self._seq: int = 0
        self._current_tick: Optional[Dict[str, Any]] = None
        self._tick_event: Optional[asyncio.Event] = None

        # Per-seq synchronization barriers
        self._maestro_futures: Dict[int, asyncio.Future[Dict[str, Any]]] = {}
        self._musician_results: Dict[int, Dict[str, Dict[str, Any]]] = {}
        self._musician_events: Dict[int, asyncio.Event] = {}
        self._measure_contexts: Dict[int, Dict[str, Any]] = {}
        self._context_events: Dict[int, asyncio.Event] = {}

    @property
    def is_connected(self) -> bool:
        return self._last_heartbeat is not None and (time.monotonic() - self._last_heartbeat) < self.HEARTBEAT_TTL_SEC

    def record_heartbeat(self, engine_info: Optional[str] = None) -> bool:
        was_connected = self.is_connected
        self._last_heartbeat = time.monotonic()
        if engine_info:
            self.engine_info = engine_info
        return not was_connected

    def open_tick(
        self,
        measure: int,
        bpm: float,
        base_bpm: float,
        deadline_ms: float,
        harmonic_context: str,
        is_cadenza: bool,
        forced_directive: Optional[str],
        faulted_agents: List[str],
        ready_agents: Optional[List[str]] = None,
    ) -> int:
        self._seq += 1
        seq = self._seq
        loop = asyncio.get_running_loop()

        self._maestro_futures[seq] = loop.create_future()
        self._musician_results[seq] = {}
        self._musician_events[seq] = asyncio.Event()
        self._context_events[seq] = asyncio.Event()

        self._current_tick = {
            "boot_id": self.boot_id,
            "seq": seq,
            "measure": measure,
            "bpm": bpm,
            "base_bpm": base_bpm,
            "deadline_ms": round(deadline_ms, 1),
            "harmonic_context": harmonic_context,
            "is_cadenza": is_cadenza,
            "forced_directive": forced_directive or "none",
            "faulted_csv": ",".join(sorted(faulted_agents)),
            "ready_csv": ",".join(sorted(ready_agents or [])),
        }

        # Wake up MetronomeArtifact.java long-poll immediately
        if self._tick_event is not None:
            self._tick_event.set()
        self._tick_event = asyncio.Event()

        # Cleanup old seqs
        old = seq - 6
        self._maestro_futures.pop(old, None)
        self._musician_results.pop(old, None)
        self._musician_events.pop(old, None)
        self._measure_contexts.pop(old, None)
        self._context_events.pop(old, None)

        return seq

    async def wait_for_tick(
        self, last_seq: int, client_boot_id: str = "", timeout_sec: float = 12.0
    ) -> Dict[str, Any]:
        # If FastAPI restarted, client_boot_id != self.boot_id -> treat last_seq as 0 so JVM never deadlocks
        effective_last_seq = 0 if (client_boot_id and client_boot_id != self.boot_id) else last_seq
        if self._current_tick and self._current_tick["seq"] > effective_last_seq:
            return self._current_tick

        if self._tick_event is None:
            self._tick_event = asyncio.Event()
        ev = self._tick_event
        try:
            await asyncio.wait_for(ev.wait(), timeout=timeout_sec)
        except asyncio.TimeoutError:
            return {"boot_id": self.boot_id, "seq": effective_last_seq, "idle": True}

        if self._current_tick and self._current_tick["seq"] > effective_last_seq:
            return self._current_tick
        return {"boot_id": self.boot_id, "seq": effective_last_seq, "idle": True}

    def submit_maestro_decision(self, payload: Dict[str, Any]) -> None:
        seq = int(payload.get("seq", 0))
        fut = self._maestro_futures.get(seq)
        if fut and not fut.done():
            fut.set_result(payload)

    async def wait_maestro_decision(self, seq: int, timeout_sec: float = 1.8) -> Optional[Dict[str, Any]]:
        fut = self._maestro_futures.get(seq)
        if not fut:
            return None
        try:
            return await asyncio.wait_for(fut, timeout=timeout_sec)
        except asyncio.TimeoutError:
            return None

    def set_measure_context(self, seq: int, ctx: Dict[str, Any]) -> None:
        self._measure_contexts[seq] = ctx
        ev = self._context_events.get(seq)
        if ev:
            ev.set()

    def get_measure_context(self, seq: int) -> Optional[Dict[str, Any]]:
        return self._measure_contexts.get(seq)

    async def wait_measure_context(self, seq: int, timeout_sec: float = 0.8) -> Optional[Dict[str, Any]]:
        """Eliminates the race condition between maestro_decision HTTP 200 and musician_decision arrival."""
        ctx = self._measure_contexts.get(seq)
        if ctx is not None:
            return ctx
        ev = self._context_events.get(seq)
        if ev is None:
            return None
        try:
            await asyncio.wait_for(ev.wait(), timeout=timeout_sec)
        except asyncio.TimeoutError:
            return self._measure_contexts.get(seq)
        return self._measure_contexts.get(seq)

    def submit_musician_result(self, seq: int, agent_id: str, result_bundle: Dict[str, Any]) -> None:
        bucket = self._musician_results.get(seq)
        if bucket is None:
            return
        bucket[agent_id] = result_bundle
        if len(bucket) >= 4:
            ev = self._musician_events.get(seq)
            if ev:
                ev.set()

    async def wait_musicians(self, seq: int, timeout_sec: float) -> Dict[str, Dict[str, Any]]:
        ev = self._musician_events.get(seq)
        if ev and not ev.is_set():
            try:
                await asyncio.wait_for(ev.wait(), timeout=max(0.25, timeout_sec))
            except asyncio.TimeoutError:
                pass
        return dict(self._musician_results.get(seq, {}))

    @staticmethod
    def parse_comp_plan(comp_plan_str: str) -> Dict[str, str]:
        plan: Dict[str, str] = {}
        if not comp_plan_str:
            return plan
        for pair in comp_plan_str.split(";"):
            if "=" in pair:
                missing, helper = pair.split("=", 1)
                missing, helper = missing.strip(), helper.strip()
                if missing and helper:
                    plan[missing] = helper
        return plan
