from __future__ import annotations

import asyncio
import os
import time
import uuid
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from .agents import (
    MaestroAgent,
    MusicianAgent,
    _parse_vel_delta,
    fold_to_instrument_range,
    select_ornament_anchor,
)
from .artifacts import AcousticSpaceArtifact, MetronomeArtifact, SheetMusicArtifact
from .harmony_guardian import HarmonyGuardian
from .jacamo_bridge import JaCaMoBridge
from .llm_interpreter import LLMInterpreter
from .models import (
    AgentDecisionDetail,
    AgentDecisionPayload,
    AgentTimingMetrics,
    ChordSpec,
    HarmonyCorrectionLog,
    MeasureBundle,
    NoteSpec,
    ScheduledMidiEvent,
)
from .moise_org import AGENT_DISPLAY_NAMES, MoiseOrganization
from .score_canon_d import INSTRUMENT_CHANNELS, get_cycle_measure, midi_to_name

BroadcastFn = Callable[[Dict[str, Any]], Awaitable[None]]


class JaCaMoRequiredError(RuntimeError):
    """Raised when strict --require-jacamo mode loses JVM availability."""


class LookAheadSyncScheduler:
    """
    Look-Ahead Measure Buffering & Measure-Batched Timestamped MIDI Scheduler ([SYNC-01 / 7-B]).
    Dual-Mode Architecture:
      - JaCaMo 1.3.1 JVM Mode (when real JaCaMo Jason/CArtAgO/Moise+ is connected via /api/jacamo/*)
      - Standalone Python MAS Mode (automatic seamless fallback when JaCaMo JVM is not running)
    Enforces Ensemble Minimum Quorum = 2 via MaestroAgent HOLD/STANDBY ([SYNC-06 / 9-A]).
    """

    SAFETY_MARGIN_MS = 240.0
    PRE_ROLL_LEAD_SEC = 0.40
    PREEMPTIVE_REBUFFER_MIN_MS = 750.0
    MAESTRO_HALT_STAGGER_SEC = 0.14
    MAX_CONSECUTIVE_ERRORS = 3

    def __init__(
        self,
        broadcast: BroadcastFn,
        jacamo_bridge: Optional[JaCaMoBridge] = None,
        require_jacamo: Optional[bool] = None,
        allow_jacamo: bool = True,
    ) -> None:
        self.broadcast = broadcast

        self.metronome = MetronomeArtifact(initial_bpm=72.0)
        self.sheet_music = SheetMusicArtifact("Pachelbel - Canon in D")
        self.acoustic_space = AcousticSpaceArtifact()
        self.moise = MoiseOrganization()
        self.harmony_guardian = HarmonyGuardian()
        self.llm = LLMInterpreter()
        self.allow_jacamo: bool = allow_jacamo
        self.jacamo_bridge: JaCaMoBridge = jacamo_bridge if jacamo_bridge is not None else JaCaMoBridge()
        if require_jacamo is None:
            self.require_jacamo: bool = os.environ.get("ORCHESTRA_REQUIRE_JACAMO", "").strip().lower() in ("1", "true", "yes")
        else:
            self.require_jacamo = bool(require_jacamo)

        self.maestro = MaestroAgent(self.metronome, self.acoustic_space, self.moise)
        self.musicians: List[MusicianAgent] = [
            MusicianAgent(
                "violin_1", "Concertmaster",
                self.sheet_music, self.acoustic_space, self.moise, self.harmony_guardian, self.llm,
            ),
            MusicianAgent(
                "violin_2", "CanonLeader",
                self.sheet_music, self.acoustic_space, self.moise, self.harmony_guardian, self.llm,
            ),
            MusicianAgent(
                "piano", "SectionLeader",
                self.sheet_music, self.acoustic_space, self.moise, self.harmony_guardian, self.llm,
            ),
            MusicianAgent(
                "cello", "Instrumentalist",
                self.sheet_music, self.acoustic_space, self.moise, self.harmony_guardian, self.llm,
            ),
        ]
        self._musician_map: Dict[str, MusicianAgent] = {m.agent_id: m for m in self.musicians}

        self.running: bool = False
        self.paused: bool = False
        self.quorum_hold: bool = False
        self.maestro_faulted: bool = False
        self._maestro_halted_agents: Set[str] = set()
        self._maestro_halt_seq: int = 0
        self._pause_started_wall: float = 0.0
        self._resume_event_obj: Optional[asyncio.Event] = None
        self._fault_changed_event_obj: Optional[asyncio.Event] = None
        self._fault_version: int = 0
        self.auto_chaos_m12: bool = False
        self._task: Optional[asyncio.Task[None]] = None
        self._server_t0: float = 0.0
        self._playing_measure: int = 0
        self._buffered_bundles: Dict[int, MeasureBundle] = {}
        self._last_buffered_event_count: int = 0

    @property
    def _resume_event(self) -> asyncio.Event:
        if self._resume_event_obj is None:
            self._resume_event_obj = asyncio.Event()
            self._resume_event_obj.set()
        return self._resume_event_obj

    @property
    def _fault_changed_event(self) -> asyncio.Event:
        if self._fault_changed_event_obj is None:
            self._fault_changed_event_obj = asyncio.Event()
        return self._fault_changed_event_obj

    def healthy_instrument_count(self) -> int:
        return sum(1 for m in self.musicians if not m.is_faulted)

    @property
    def engine_mode(self) -> str:
        return "jacamo_jvm" if (self.allow_jacamo and self.jacamo_bridge.is_connected) else "python_mas"

    def get_elapsed_ms(self) -> float:
        if not self.running or self._server_t0 <= 0:
            return 0.0
        ref_wall = self._pause_started_wall if self.paused else time.monotonic()
        return (ref_wall - self._server_t0) * 1000.0

    def get_status(self) -> Dict[str, Any]:
        elapsed_ms = self.get_elapsed_ms()
        return {
            "type": "state_snapshot",
            "running": self.running,
            "paused": self.paused,
            "quorum_hold": self.quorum_hold,
            "maestro_faulted": self.maestro_faulted,
            "maestro_halted_agents": sorted(self._maestro_halted_agents),
            "healthy_count": self.healthy_instrument_count(),
            "min_quorum": self.moise.MIN_ENSEMBLE_QUORUM,
            "dynamic_plateau": self.moise.dynamic_plateau,
            "persistent_mood": self.moise.persistent_mood,
            "engine_mode": self.engine_mode,
            "jacamo_connected": self.allow_jacamo and self.jacamo_bridge.is_connected,
            "jacamo_info": self.jacamo_bridge.engine_info,
            "require_jacamo": self.require_jacamo,
            "playing_measure": self._playing_measure,
            "buffered_measure": self.metronome.current_measure,
            "bpm": self.metronome.current_bpm,
            "base_bpm": self.metronome.base_bpm,
            "elapsed_ms": round(elapsed_ms, 1),
            "simulated_latency_ms": self.llm.simulated_latency_ms,
            "use_ollama": self.llm.use_ollama,
            "ollama_model": self.llm.ollama_model,
            "ollama_ok": self.llm.last_ollama_ok,
            "ollama_error": self.llm.last_ollama_error,
            "harmony_engine": self.harmony_guardian.engine_name,
            "crisis_active": self.moise.crisis_active,
            "faulted_agents": sorted(self.moise.faulted_agents),
            "compensation_map": dict(self.moise.compensation_map),
            "auto_chaos_m12": self.auto_chaos_m12,
            "manual_cadenza": self.moise.manual_cadenza,
            "buffered_events_count": self._last_buffered_event_count,
        }

    def get_mid_stream_sync_payload(self) -> Optional[Dict[str, Any]]:
        """Returns active & buffered MeasureBundles plus exact elapsed_ms for mid-stream WebSocket join/reconnect."""
        if not self.running or not self._buffered_bundles:
            return None
        bundles = [
            self._buffered_bundles[m].model_dump()
            for m in sorted(self._buffered_bundles.keys())
            if m >= max(1, self._playing_measure)
        ]
        return {
            "type": "session_sync",
            "running": self.running,
            "paused": self.paused,
            "maestro_faulted": self.maestro_faulted,
            "maestro_halted_agents": sorted(self._maestro_halted_agents),
            "quorum_hold": self.quorum_hold,
            "engine_mode": self.engine_mode,
            "playing_measure": self._playing_measure,
            "buffered_measure": self.metronome.current_measure,
            "bpm": self.metronome.current_bpm,
            "base_bpm": self.metronome.base_bpm,
            "server_elapsed_ms": round(self.get_elapsed_ms(), 2),
            "bundles": bundles,
        }

    async def start(self, bpm: Optional[float] = None) -> None:
        if self.maestro_faulted:
            await self.broadcast({
                "type": "system_event",
                "level": "danger",
                "title": "MaestroAgent Unwell",
                "detail": "MaestroAgent is incapacitated (stomach ache). Recover Maestro before starting the concert.",
            })
            return

        if self.require_jacamo and not (self.allow_jacamo and self.jacamo_bridge.is_connected):
            await self.broadcast({
                "type": "system_event",
                "level": "danger",
                "title": "JaCaMo JVM Required",
                "detail": "Strict --require-jacamo mode is active, but JaCaMo 1.3.1 JVM is not connected. Start JVM via run_orchestra.py or jacamo/run_jacamo.ps1.",
            })
            return

        if self.running:
            await self.stop()

        self.metronome.reset(bpm=bpm if bpm is not None else self.metronome.base_bpm)
        self.acoustic_space.reset()
        self.moise.reset()
        for m in self.musicians:
            m.is_faulted = False
        self._buffered_bundles.clear()
        self._last_buffered_event_count = 0
        self._playing_measure = 0
        self.paused = False
        self.quorum_hold = False
        self.maestro_faulted = False
        self._maestro_halted_agents.clear()
        self._maestro_halt_seq += 1
        self._pause_started_wall = 0.0
        self._resume_event.set()
        self._fault_changed_event.clear()
        self._fault_version = 0
        self.running = True

        self._task = asyncio.create_task(self._run_loop())

    async def pause(self, reason: str = "Session paused (sleep / audio suspended).") -> None:
        if not self.running or self.paused:
            return
        self.paused = True
        self._pause_started_wall = time.monotonic()
        self._resume_event.clear()
        await self.broadcast({
            "type": "session_paused",
            "reason": reason,
            "playing_measure": self._playing_measure,
            "server_elapsed_ms": round(self.get_elapsed_ms(), 2),
        })

    async def resume(self) -> None:
        if not self.running or not self.paused or self.maestro_faulted:
            return
        paused_sec = max(0.0, time.monotonic() - self._pause_started_wall)
        # Shift server_t0 forward by paused_sec + pre-roll margin so resumed measure aligns cleanly
        self._server_t0 += paused_sec + 0.15
        self.paused = False
        self._pause_started_wall = 0.0
        self._resume_event.set()
        sync_payload = self.get_mid_stream_sync_payload()
        await self.broadcast({
            "type": "session_resumed",
            "server_elapsed_ms": round(self.get_elapsed_ms(), 2),
            "playing_measure": self._playing_measure,
            "bundles": sync_payload["bundles"] if sync_payload else [],
        })

    async def stop(self) -> None:
        self.running = False
        self.paused = False
        self.quorum_hold = False
        self.maestro_faulted = False
        self._maestro_halted_agents.clear()
        self._maestro_halt_seq += 1
        self.moise.maestro_faulted = False
        self._resume_event.set()
        self._fault_changed_event.set()
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
        await self.broadcast({"type": "session_stopped"})

    async def set_bpm(self, new_bpm: float) -> None:
        val = self.metronome.set_bpm(new_bpm, update_base=True)
        await self.broadcast({
            "type": "control_ack",
            "action": "set_bpm",
            "bpm": val,
            "base_bpm": val,
            "message": f"MetronomeArtifact updated to {val} BPM (applied on next buffered measure).",
        })

    async def set_latency(
        self,
        latency_ms: Optional[int] = None,
        use_ollama: Optional[bool] = None,
        ollama_model: Optional[str] = None,
    ) -> None:
        self.llm.configure(
            simulated_latency_ms=latency_ms,
            use_ollama=use_ollama,
            ollama_model=ollama_model,
        )
        mode_msg = (
            f"Ollama LLM enabled ({self.llm.ollama_model})"
            if self.llm.use_ollama
            else f"LLMInterpreter latency set to {self.llm.simulated_latency_ms} ms (Constrained AI mode)."
        )
        await self.broadcast({
            "type": "control_ack",
            "action": "set_latency",
            "simulated_latency_ms": self.llm.simulated_latency_ms,
            "use_ollama": self.llm.use_ollama,
            "ollama_model": self.llm.ollama_model,
            "message": mode_msg,
        })

    async def inject_agent_fault(self, agent: str, enabled: bool) -> None:
        if agent not in self.moise.VALID_INSTRUMENTS:
            return
        label = AGENT_DISPLAY_NAMES.get(agent, agent)
        musician = self._musician_map.get(agent)
        if enabled:
            self.moise.inject_fault(agent)
            if musician:
                musician.set_faulted(True)
            # Option B: reflect immediate 0 ms mid-measure string snap in AcousticSpaceArtifact
            if self._playing_measure > 0:
                self.acoustic_space.update_agent_level(self._playing_measure, agent, 0)
            if self.metronome.current_measure > self._playing_measure:
                self.acoustic_space.update_agent_level(self.metronome.current_measure, agent, 0)
            msg = f"Fault injected into {label}: instant 0 ms audio mute + pre-emptive re-buffer of next measure."
        else:
            self.moise.heal_fault(agent)
            if musician:
                musician.set_faulted(False)
            msg = f"{label} repaired — pre-emptive re-buffer queued for clean handoff on the next measure."

        self._fault_version += 1
        self._fault_changed_event.set()
        await self.broadcast({
            "type": "control_ack",
            "action": "agent_fault",
            "agent": agent,
            "enabled": enabled,
            "faulted_agents": sorted(self.moise.faulted_agents),
            "healthy_count": self.healthy_instrument_count(),
            "message": msg,
        })

    async def inject_maestro_fault(self, enabled: bool) -> None:
        """
        Agent-driven MaestroAgent illness / incapacitation (e.g. stomach ache):
          1) MaestroAgent stops conducting and signals 'maestro_unwell' in AcousticSpaceArtifact.
          2) Each healthy MusicianAgent independently perceives Maestro halted, stops its own instrument
             (publishing velocity=0 + BDI thought), and emits agent_maestro_halt.
          3) ONLY once all instruments have stopped playing do the measures freeze (maestro_hold).
          4) On recovery, all agents resume cleanly from the frozen measure with re-anchored clocks.
        """
        enabled = bool(enabled)
        self.maestro_faulted = enabled
        self.moise.maestro_faulted = enabled
        self._maestro_halt_seq += 1
        my_seq = self._maestro_halt_seq
        self._fault_version += 1
        self._fault_changed_event.set()

        if enabled:
            self._maestro_halted_agents.clear()
            start_msg = (
                "MaestroAgent unwell (stomach ache) — stopped conducting; "
                "musician agents are perceiving the halt..."
            )
            self.acoustic_space.set_directive("maestro_unwell", start_msg)
            await self.broadcast({
                "type": "maestro_unwell_started",
                "maestro_faulted": True,
                "playing_measure": self._playing_measure,
                "directive": start_msg,
                "thought": "Stomach ache! Stopping baton — cannot conduct!",
            })
            await self.broadcast({
                "type": "control_ack",
                "action": "maestro_fault",
                "maestro_faulted": True,
                "message": start_msg,
            })

            if self.running:
                # Decentralized agent perception cascade: each musician notices Maestro stopped & halts itself!
                halt_order = [
                    ("violin_1", 1.0, "Maestro stopped conducting — halting my Violin 1!"),
                    ("violin_2", 2.0, "Noticed Maestro halted — stopping my Violin 2!"),
                    ("piano", 3.0, "Maestro is unwell — stopping Piano accompaniment!"),
                    ("cello", 4.0, "Maestro stopped — ending Cello phrase and halting!"),
                ]

                async def _musician_perceive_and_halt(agent_id: str, step_mult: float, thought_txt: str) -> None:
                    musician = self._musician_map.get(agent_id)
                    if not musician:
                        return
                    if not musician.is_faulted:
                        await asyncio.sleep(self.MAESTRO_HALT_STAGGER_SEC * step_mult)
                    if not self.running or not self.maestro_faulted or self._maestro_halt_seq != my_seq:
                        return
                    self._maestro_halted_agents.add(agent_id)
                    if self._playing_measure > 0:
                        self.acoustic_space.update_agent_level(self._playing_measure, agent_id, 0)
                    await self.broadcast({
                        "type": "agent_maestro_halt",
                        "agent": agent_id,
                        "role": musician.role,
                        "already_faulted": musician.is_faulted,
                        "thought": (
                            f"{AGENT_DISPLAY_NAMES.get(agent_id, agent_id)} already silent (faulted)."
                            if musician.is_faulted
                            else thought_txt
                        ),
                        "halted_agents": sorted(self._maestro_halted_agents),
                        "all_halted": len(self._maestro_halted_agents) >= len(self.musicians),
                    })

                await asyncio.gather(
                    *(_musician_perceive_and_halt(aid, mult, txt) for aid, mult, txt in halt_order)
                )

                # Abort freeze if user already recovered Maestro mid-cascade
                if not self.running or not self.maestro_faulted or self._maestro_halt_seq != my_seq:
                    return

                # ONLY now that all musicians have independently halted, freeze measures & clock!
                if not self.paused:
                    self.paused = True
                    self._pause_started_wall = time.monotonic()
                    self._resume_event.clear()

            hold_msg = (
                "All musicians perceived MaestroAgent stopped and halted their instruments — "
                "measures frozen until Conductor recovers."
                if self.running
                else "MaestroAgent unwell (stomach ache) — recover Conductor before starting."
            )
            self.acoustic_space.set_directive("maestro_hold", hold_msg)
            await self.broadcast({
                "type": "maestro_hold",
                "active": True,
                "maestro_faulted": True,
                "all_agents_halted": True,
                "halted_agents": sorted(self._maestro_halted_agents),
                "playing_measure": self._playing_measure,
                "directive": hold_msg,
                "thought": "Stomach ache! All instruments halted — waiting to recover.",
            })
        else:
            self._maestro_halted_agents.clear()
            recover_msg = (
                f"MaestroAgent recovered — musicians resuming from Measure {max(1, self._playing_measure)}."
                if self.running
                else "MaestroAgent recovered and ready to conduct."
            )
            self.acoustic_space.set_directive("serene", recover_msg)
            await self.broadcast({
                "type": "maestro_hold",
                "active": False,
                "maestro_faulted": False,
                "halted_agents": [],
                "playing_measure": self._playing_measure,
                "directive": recover_msg,
                "thought": "Recovered — resuming orchestra!",
            })
            await self.broadcast({
                "type": "control_ack",
                "action": "maestro_fault",
                "maestro_faulted": False,
                "message": recover_msg,
            })
            if self.running and self.paused and not self.quorum_hold:
                await self.resume()

    async def heal_all_faults(self) -> None:
        was_maestro_faulted = self.maestro_faulted
        self.moise.faulted_agents.clear()
        for m in self.musicians:
            m.set_faulted(False)
        self._fault_version += 1
        self._fault_changed_event.set()
        await self.broadcast({
            "type": "control_ack",
            "action": "agent_fault",
            "faulted_agents": [],
            "healthy_count": self.healthy_instrument_count(),
            "message": "All instrument agents repaired — clean stigmergic handoff to full ensemble.",
        })
        if was_maestro_faulted:
            await self.inject_maestro_fault(False)

    async def set_auto_chaos_m12(self, enabled: bool) -> None:
        self.auto_chaos_m12 = enabled
        await self.broadcast({
            "type": "control_ack",
            "action": "auto_chaos_m12",
            "auto_chaos_m12": enabled,
            "message": "Measure 12 auto-fault scenario (Violin1Agent) " + ("enabled." if enabled else "disabled."),
        })

    async def trigger_directive(self, directive: str) -> None:
        next_m = self.metronome.current_measure + 1
        if directive == "normal":
            self.moise.clear_directives()
            msg = "MaestroAgent reset to normal baroque expression."
        elif directive == "crescendo":
            self.moise.trigger_crescendo(next_m)
            msg = f"Moise+ Obligation active: crescendo (Measures {next_m}–{next_m + 1}, velocity >= +15)."
        elif directive == "diminuendo":
            self.moise.trigger_diminuendo(next_m)
            msg = f"Moise+ Obligation active: diminuendo (Measures {next_m}–{next_m + 1})."
        elif directive == "dramatic":
            self.moise.trigger_dramatic()
            msg = "MaestroAgent directive: dramatic & passionate transition."
        elif directive == "cadenza_toggle":
            self.moise.trigger_cadenza(not self.moise.manual_cadenza)
            msg = (
                "Moise+ Permission granted: Cadenza ornamentation enabled for Concertmaster (Violin1Agent)."
                if self.moise.manual_cadenza
                else "Moise+ Permission revoked: Cadenza ornamentation disabled."
            )
        else:
            msg = f"Directive issued: {directive}"

        await self.broadcast({
            "type": "control_ack",
            "action": "directive",
            "directive": directive,
            "manual_cadenza": self.moise.manual_cadenza,
            "message": msg,
        })

    # ==================== JACAMO 1.3.1 JVM BRIDGE HANDLERS ====================

    async def handle_jacamo_heartbeat(self, engine_info: str) -> Dict[str, Any]:
        newly_connected = self.jacamo_bridge.record_heartbeat(engine_info)
        if newly_connected:
            await self.broadcast({
                "type": "engine_status",
                "engine_mode": "jacamo_jvm",
                "jacamo_connected": True,
                "jacamo_info": self.jacamo_bridge.engine_info,
            })
        return {"ok": True, "engine_mode": self.engine_mode}

    async def consult_llm_for_jacamo(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Called concurrently by Jason's orchestra.consult_llm internal action."""
        agent = str(payload.get("agent", "violin_1"))
        role = str(payload.get("role", "Instrumentalist"))
        measure = int(payload.get("measure", 1))
        mood = str(payload.get("mood", "serene"))
        directive = str(payload.get("directive", ""))
        harmonic_context = str(payload.get("harmonic_context", ""))
        acoustic_feedback = payload.get("acoustic_feedback") or self.acoustic_space.get_summary(measure - 1)
        can_ornament = bool(payload.get("can_ornament", False))
        comp_csv = str(payload.get("comp_targets", ""))
        comp_targets = [x.strip() for x in comp_csv.split(",") if x.strip()]
        comp_strategy = str(payload.get("comp_strategy", "auto"))
        deadline_ms = float(payload.get("deadline_ms", 2500.0))

        await self.broadcast({
            "type": "agent_stage",
            "measure": measure,
            "agent": agent,
            "stage": "LLM_THINKING",
            "detail": "Jason BDI agent consulting LLMInterpreter...",
        })

        vel_obl = self.moise.get_velocity_obligation(measure)
        budget_sec = max(0.18, (deadline_ms - 140.0) / 1000.0)
        try:
            detail, source = await asyncio.wait_for(
                self.llm.interpret(
                    agent=agent,
                    role=role,
                    measure=measure,
                    harmonic_context=harmonic_context,
                    conductor_mood=mood,
                    conductor_directive=directive,
                    acoustic_feedback=acoustic_feedback,
                    velocity_obligation=vel_obl,
                    can_ornament=can_ornament,
                    compensating_targets=comp_targets,
                    timeout_sec=budget_sec,
                ),
                timeout=budget_sec,
            )
            if source == "ollama":
                src_tag = "jacamo_ollama"
            elif source in ("ollama_sanitized", "ollama_rejected"):
                src_tag = source
            else:
                src_tag = "jacamo_bdi"
        except asyncio.TimeoutError:
            sign = "+" if vel_obl >= 0 else ""
            detail = AgentDecisionDetail(
                velocity_adjustment=f"{sign}{vel_obl}",
                articulation="legato_safe",
                octave_shift=0,
                ornamentation="none",
                reasoning=(
                    f"[Jason BDI + DeadlineGuard] {round(deadline_ms)} ms limit reached: "
                    "committed safe SheetMusicArtifact notes on time."
                ),
            )
            src_tag = "deadline_fallback"

        return {
            "velocity_adjustment": detail.velocity_adjustment,
            "articulation": detail.articulation,
            "octave_shift": detail.octave_shift,
            "ornamentation": detail.ornamentation,
            "reasoning": detail.reasoning,
            "source": src_tag,
        }

    async def process_jacamo_musician_decision(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Called by CArtAgO AcousticSpaceArtifact.submit_musician_decision() for each Jason agent."""
        seq = int(payload.get("seq", 0))
        agent_id = str(payload.get("agent", ""))
        ctx = await self.jacamo_bridge.wait_measure_context(seq, timeout_sec=0.8)
        musician = self._musician_map.get(agent_id)
        if not ctx or not musician:
            return {"avg_velocity": 0, "ok": False}

        measure: int = ctx["measure"]
        bpm: float = ctx["bpm"]
        start_offset_ms: float = ctx["start_offset_ms"]
        chords: List[ChordSpec] = ctx["chords"]
        harmonic_context: str = ctx["harmonic_context"]
        conductor_directive: str = ctx["conductor_directive"]
        is_cadenza: bool = ctx["is_cadenza"]
        deadline_ms: float = ctx["remaining_deadline_ms"]
        prev_acoustic = self.acoustic_space.get_summary(measure - 1)

        is_faulted = bool(payload.get("faulted", False))
        source = str(payload.get("source", "jacamo_bdi"))
        llm_ms = float(payload.get("llm_ms", 0.0))
        total_ms = float(payload.get("total_ms", llm_ms + 8.0))
        comp_csv = str(payload.get("comp_targets", ""))
        comp_targets = [x.strip() for x in comp_csv.split(",") if x.strip()]
        comp_strategy = str(payload.get("comp_strategy", "auto"))

        raw_oct = payload.get("octave_shift", 0)
        if raw_oct is None or isinstance(raw_oct, bool):
            safe_octave_shift = 0
        else:
            try:
                safe_octave_shift = max(-1, min(1, int(raw_oct)))
            except (TypeError, ValueError):
                safe_octave_shift = 0

        detail = AgentDecisionDetail(
            velocity_adjustment=str(payload.get("velocity_adjustment", "+0")),
            articulation=str(payload.get("articulation", "legato")),
            octave_shift=safe_octave_shift,
            ornamentation=str(payload.get("ornamentation", "none")),
            reasoning=str(payload.get("reasoning", "Jason BDI decision.")),
        )

        if is_faulted:
            decision = AgentDecisionPayload(
                agent=agent_id,
                role=musician.role,
                measure=measure,
                harmonic_context=harmonic_context,
                conductor_directive=conductor_directive,
                acoustic_feedback=prev_acoustic,
                decision=detail,
            )
            timing = AgentTimingMetrics(
                agent=agent_id,
                role=musician.role,
                status="FAULT_SILENT",
                perceive_ms=2.0,
                llm_ms=0.0,
                harmony_ms=0.0,
                total_ms=round(total_ms, 1),
                deadline_ms=round(deadline_ms, 1),
                headroom_ms=round(deadline_ms - total_ms, 1),
                source="jacamo_fault",
            )
            self.jacamo_bridge.submit_musician_result(
                seq,
                agent_id,
                {"events": [], "decision": decision, "timing": timing, "harmony_logs": [], "avg_vel": 0},
            )
            await self.broadcast({
                "type": "agent_stage",
                "measure": measure,
                "agent": agent_id,
                "stage": "FAULT_SILENT",
                "detail": "Jason BDI agent faulted (vel=0)",
                "total_ms": timing.total_ms,
            })
            return {"avg_velocity": 0, "ok": True}

        # Apply score + BDI-selected compensation strategy ([JCM-07 / 1-A]) + gradual ramp ([ORG-03 / 3-B]) + HarmonyGuardian
        t_h0 = time.perf_counter()
        base_notes, extra_comp_notes = musician._build_compensation_notes(
            measure, comp_targets, chords, comp_strategy=comp_strategy
        )
        vel_obl = self.moise.get_velocity_obligation(measure)
        raw_vel_delta = _parse_vel_delta(detail.velocity_adjustment)
        expressive_delta = raw_vel_delta - vel_obl

        can_ornament = self.moise.can_ornament(agent_id, is_cadenza)
        working_notes: List[Tuple[NoteSpec, bool, Optional[str]]] = [(n, False, None) for n in base_notes]
        for cn, missing_agent in extra_comp_notes:
            working_notes.append((cn, False, missing_agent))

        if can_ornament and detail.ornamentation != "none" and working_notes:
            orn_beat = 3.5 if detail.ornamentation == "passing_tone_on_beat_4" else 1.5
            anchor = select_ornament_anchor(working_notes, orn_beat)
            candidate_midi = anchor.midi + (1 if measure % 2 == 1 else 2)
            working_notes.append(
                (
                    NoteSpec(
                        beat=orn_beat,
                        duration_beats=0.45,
                        midi=fold_to_instrument_range(agent_id, min(91, candidate_midi)),
                        velocity=min(115, anchor.velocity + 6),
                    ),
                    True,
                    None,
                )
            )

        art_dur_mult = 0.96
        if "staccato" in detail.articulation:
            art_dur_mult = 0.55
        elif "marcato" in detail.articulation:
            art_dur_mult = 0.80
        elif "legato" in detail.articulation or "cantabile" in detail.articulation:
            art_dur_mult = 0.98

        beat_ms = (60.0 / bpm) * 1000.0
        harmony_logs: List[HarmonyCorrectionLog] = []
        scheduled_events: List[ScheduledMidiEvent] = []
        velocities_used: List[int] = []

        for note, is_orn, comp_for in working_notes:
            shifted_midi = fold_to_instrument_range(agent_id, note.midi + (detail.octave_shift * 12))
            validated_midi, h_log = self.harmony_guardian.validate_note(
                measure=measure,
                agent=agent_id,
                beat=note.beat,
                midi=shifted_midi,
                chords=chords,
                is_ornament=is_orn,
            )
            if h_log is not None:
                harmony_logs.append(h_log)

            is_comp = comp_for is not None
            beat_obl = self.moise.get_velocity_obligation_at_beat(measure, note.beat)
            note_vel_delta = beat_obl + expressive_delta
            if beat_obl > 0 and note_vel_delta < beat_obl:
                note_vel_delta = beat_obl
            elif beat_obl < 0 and note_vel_delta > beat_obl:
                note_vel_delta = beat_obl
            final_vel = max(28, min(122, note.velocity + note_vel_delta + (6 if is_comp else 0)))
            velocities_used.append(final_vel)

            ts_ms = start_offset_ms + (note.beat * beat_ms)
            dur_ms = max(90.0, note.duration_beats * beat_ms * art_dur_mult)
            scheduled_events.append(
                ScheduledMidiEvent(
                    event_id=f"m{measure}-{agent_id}-{uuid.uuid4().hex[:6]}",
                    timestamp_ms=round(ts_ms, 2),
                    end_timestamp_ms=round(ts_ms + dur_ms, 2),
                    measure=measure,
                    beat=note.beat,
                    duration_ms=round(dur_ms, 2),
                    channel=INSTRUMENT_CHANNELS[agent_id],
                    agent=agent_id,
                    midi=validated_midi,
                    note_name=midi_to_name(validated_midi),
                    velocity=final_vel,
                    articulation=detail.articulation,
                    is_ornament=is_orn,
                    harmony_corrected=h_log is not None,
                    original_midi=shifted_midi if h_log is not None else None,
                    compensated=is_comp,
                    compensated_for=comp_for,
                )
            )

        t_harm = round((time.perf_counter() - t_h0) * 1000.0, 2)
        avg_vel = int(round(sum(velocities_used) / len(velocities_used))) if velocities_used else 0
        status = (
            "FALLBACK_DEADLINE"
            if source == "deadline_fallback"
            else ("COMPENSATING" if comp_targets else "BUFFERED")
        )

        decision = AgentDecisionPayload(
            agent=agent_id,
            role=musician.role,
            measure=measure,
            harmonic_context=harmonic_context,
            conductor_directive=conductor_directive,
            acoustic_feedback=prev_acoustic,
            decision=detail,
        )
        timing = AgentTimingMetrics(
            agent=agent_id,
            role=musician.role,
            status=status,
            perceive_ms=6.0,
            llm_ms=round(llm_ms, 1),
            harmony_ms=t_harm,
            total_ms=round(total_ms + t_harm, 1),
            deadline_ms=round(deadline_ms, 1),
            headroom_ms=round(deadline_ms - (total_ms + t_harm), 1),
            source=source,
        )

        self.jacamo_bridge.submit_musician_result(
            seq,
            agent_id,
            {
                "events": scheduled_events,
                "decision": decision,
                "timing": timing,
                "harmony_logs": harmony_logs,
                "avg_vel": avg_vel,
            },
        )

        await self.broadcast({
            "type": "agent_stage",
            "measure": measure,
            "agent": agent_id,
            "stage": status,
            "detail": f"Jason BDI: {len(scheduled_events)} notes ({round(timing.total_ms)} ms)",
            "total_ms": timing.total_ms,
            "headroom_ms": timing.headroom_ms,
        })
        return {"avg_velocity": avg_vel, "ok": True}

    # ==================== MEASURE-BATCHED LOOK-AHEAD LOOP & QUORUM HOLD ====================

    async def _wait_for_ensemble_quorum(self, upcoming_measure: int, wait_current_end_wall: Optional[float] = None) -> bool:
        """
        Enforces Ensemble Minimum Quorum = 2 ([SYNC-06 / 9-A]):
        When healthy_count < 2 (3 or 4 instruments faulted), MaestroAgent enters HOLD / STANDBY:
          1) Lets the currently playing measure finish cleanly (if any), then freezes MetronomeArtifact
             so empty measures never advance.
          2) Waits via _fault_changed_event until >= 2 instruments are healthy again.
          3) Re-anchors _server_t0 on resume and returns True so the caller triggers session_resumed.
        """
        if self.healthy_instrument_count() >= self.moise.MIN_ENSEMBLE_QUORUM:
            return False

        # Finish playing current measure cleanly before freezing
        if wait_current_end_wall is not None:
            rem = wait_current_end_wall - time.monotonic()
            if rem > 0:
                await asyncio.sleep(rem)

        if self.healthy_instrument_count() >= self.moise.MIN_ENSEMBLE_QUORUM or not self.running:
            return False

        self.quorum_hold = True
        self.moise.crisis_active = True
        self.moise.compensation_map.clear()
        hold_msg = (
            f"MaestroAgent HOLD / STANDBY (Quorum < {self.moise.MIN_ENSEMBLE_QUORUM}): "
            f"Only {self.healthy_instrument_count()} healthy musician(s). "
            f"Frozen before Measure {upcoming_measure} until at least {self.moise.MIN_ENSEMBLE_QUORUM} instruments recover."
        )
        self.acoustic_space.set_directive("quorum_hold", hold_msg)
        await self.broadcast({
            "type": "quorum_hold",
            "active": True,
            "healthy_count": self.healthy_instrument_count(),
            "min_quorum": self.moise.MIN_ENSEMBLE_QUORUM,
            "paused_before_measure": upcoming_measure,
            "faulted_agents": sorted(self.moise.faulted_agents),
            "directive": hold_msg,
        })

        while self.running and self.healthy_instrument_count() < self.moise.MIN_ENSEMBLE_QUORUM:
            self._fault_changed_event.clear()
            try:
                await asyncio.wait_for(self._fault_changed_event.wait(), timeout=0.25)
            except asyncio.TimeoutError:
                pass

        self.quorum_hold = False
        if not self.running:
            return False

        # Re-anchor wall clock cleanly to exact cumulative_offset_ms + PRE_ROLL_LEAD_SEC ([SYNC-06])
        resume_offset_ms = self.metronome.cumulative_offset_ms
        self._server_t0 = time.monotonic() + self.PRE_ROLL_LEAD_SEC - (resume_offset_ms / 1000.0)
        await self.broadcast({
            "type": "quorum_hold",
            "active": False,
            "healthy_count": self.healthy_instrument_count(),
            "min_quorum": self.moise.MIN_ENSEMBLE_QUORUM,
            "resuming_measure": upcoming_measure,
            "directive": f"Ensemble quorum restored ({self.healthy_instrument_count()}/4 healthy) — resuming at Measure {upcoming_measure}.",
        })
        return True

    async def _compute_next_measure(
        self,
        available_window_ms: float,
        replace_measure: Optional[Tuple[int, float]] = None,
    ) -> MeasureBundle:
        if replace_measure is not None:
            upcoming_m, replace_start_offset_ms = replace_measure
        else:
            upcoming_m = self.metronome.current_measure + 1
            replace_start_offset_ms = None

        if self.auto_chaos_m12 and upcoming_m == 12 and "violin_1" not in self.moise.faulted_agents:
            self.moise.inject_fault("violin_1")
            if "violin_1" in self._musician_map:
                self._musician_map["violin_1"].set_faulted(True)
            if self._playing_measure > 0:
                self.acoustic_space.update_agent_level(self._playing_measure, "violin_1", 0)
            await self.broadcast({
                "type": "system_event",
                "level": "danger",
                "title": "Measure 12 Chaos Scenario",
                "detail": "Violin1Agent string snapped. AcousticSpaceArtifact detection & PianoAgent compensation activated immediately.",
            })

        deadline_ms = max(450.0, available_window_ms - self.SAFETY_MARGIN_MS)

        await self.broadcast({
            "type": "lookahead_started",
            "measure": upcoming_m,
            "deadline_ms": round(deadline_ms, 1),
            "window_ms": round(available_window_ms, 1),
            "engine_mode": self.engine_mode,
            "rebuffered": replace_start_offset_ms is not None,
        })

        # Route to Real JaCaMo 1.3.1 JVM if connected!
        if self.allow_jacamo and self.jacamo_bridge.is_connected:
            bundle = await self._compute_measure_via_jacamo(
                upcoming_m, deadline_ms, replace_start_offset_ms=replace_start_offset_ms
            )
            if bundle is not None:
                self._buffered_bundles[bundle.measure] = bundle
                return bundle
            if self.require_jacamo:
                raise JaCaMoRequiredError("JaCaMo 1.3.1 JVM timed out while strict --require-jacamo mode is enabled.")

        if self.require_jacamo:
            raise JaCaMoRequiredError("JaCaMo 1.3.1 JVM is disconnected while strict --require-jacamo mode is enabled.")

        # Standalone Python MAS path (zero breakage fallback)
        return await self._compute_measure_via_python(
            upcoming_m, deadline_ms, replace_start_offset_ms=replace_start_offset_ms
        )

    async def _compute_measure_via_jacamo(
        self,
        upcoming_m: int,
        deadline_ms: float,
        replace_start_offset_ms: Optional[float] = None,
    ) -> Optional[MeasureBundle]:
        harmonic_context = self.sheet_music.get_harmonic_context(upcoming_m)
        is_cadenza = self.sheet_music.is_cadenza(upcoming_m) or self.moise.manual_cadenza

        # Effective forced directive for JaCaMo maestro.asl (including persistent dramatic [4-A], dynamic plateau [3-B], & auto-cycle reset)
        self.moise._sync_completed_ramps(upcoming_m)
        self.moise.maybe_reset_auto_plateau(upcoming_m)
        forced_dir = self.moise.forced_directive
        if forced_dir is None:
            if self.moise.crescendo_until_measure is not None and upcoming_m <= self.moise.crescendo_until_measure:
                forced_dir = "crescendo"
            elif self.moise.diminuendo_until_measure is not None and upcoming_m <= self.moise.diminuendo_until_measure:
                forced_dir = "diminuendo"
            elif self.moise.persistent_mood == "dramatic":
                forced_dir = "dramatic"
            elif self.moise.dynamic_plateau > 0:
                forced_dir = "forte_plateau"
            elif self.moise.dynamic_plateau < 0:
                forced_dir = "piano_plateau"

        ready_agents = sorted(self.acoustic_space.consume_ready_agents())
        t0 = time.perf_counter()
        seq = self.jacamo_bridge.open_tick(
            measure=upcoming_m,
            bpm=self.metronome.current_bpm,
            base_bpm=self.metronome.base_bpm,
            deadline_ms=deadline_ms,
            harmonic_context=harmonic_context,
            is_cadenza=is_cadenza,
            forced_directive=forced_dir,
            faulted_agents=sorted(self.moise.faulted_agents),
            ready_agents=ready_agents,
        )
        # Clear one-shot forced directive once dispatched
        if self.moise.forced_directive in ("dramatic", "normal", "crescendo", "diminuendo"):
            self.moise.forced_directive = None

        maestro_res = await self.jacamo_bridge.wait_maestro_decision(seq, timeout_sec=1.5)
        if maestro_res is None:
            # JaCaMo stopped responding -> seamlessly fall back to Python MAS!
            return None

        maestro_elapsed = round((time.perf_counter() - t0) * 1000.0, 1)
        mood = str(maestro_res.get("mood", "serene"))
        directive = str(maestro_res.get("directive", "Maintain steady baroque phrasing."))
        target_bpm = float(maestro_res.get("target_bpm", self.metronome.base_bpm))
        crisis_active = bool(maestro_res.get("crisis_active", False))
        comp_plan = JaCaMoBridge.parse_comp_plan(str(maestro_res.get("comp_plan", "")))
        maestro_reasoning = str(maestro_res.get("reasoning", "[Jason BDI MaestroAgent] Deliberated on JVM."))

        # Synchronize Python mirror state with real JaCaMo MaestroAgent decision
        self.metronome.set_bpm(target_bpm, update_base=False)
        self.moise.crisis_active = crisis_active
        self.moise.compensation_map = comp_plan
        if mood == "crescendo" and (self.moise.crescendo_until_measure is None or upcoming_m > self.moise.crescendo_until_measure):
            self.moise.trigger_crescendo(upcoming_m, auto=(forced_dir != "crescendo"))
        elif mood == "diminuendo" and (self.moise.diminuendo_until_measure is None or upcoming_m > self.moise.diminuendo_until_measure):
            self.moise.trigger_diminuendo(upcoming_m, auto=(forced_dir != "diminuendo"))
        self.acoustic_space.set_directive(mood, directive)

        if replace_start_offset_ms is not None:
            measure, bpm, start_offset_ms, dur_ms = self.metronome.reallocate_current_measure(replace_start_offset_ms)
        else:
            measure, bpm, start_offset_ms, dur_ms = self.metronome.allocate_next_measure()
        chords = self.sheet_music.get_chords(measure)
        remaining_deadline_ms = max(320.0, deadline_ms - maestro_elapsed)

        # Register locked measure timestamps so incoming Jason musician HTTP submissions convert directly to MIDI events
        self.jacamo_bridge.set_measure_context(
            seq,
            {
                "measure": measure,
                "bpm": bpm,
                "start_offset_ms": start_offset_ms,
                "chords": chords,
                "harmonic_context": harmonic_context,
                "conductor_directive": directive,
                "is_cadenza": is_cadenza,
                "remaining_deadline_ms": remaining_deadline_ms,
            },
        )

        prev_acoustic = self.acoustic_space.get_summary(measure - 1)
        maestro_decision = AgentDecisionPayload(
            agent="maestro",
            role="Conductor",
            measure=measure,
            harmonic_context=harmonic_context,
            conductor_directive=directive,
            acoustic_feedback=prev_acoustic,
            decision=AgentDecisionDetail(
                velocity_adjustment="+0",
                articulation=mood,
                octave_shift=0,
                ornamentation="none",
                reasoning=maestro_reasoning,
            ),
        )
        maestro_timing = AgentTimingMetrics(
            agent="maestro",
            role="Conductor",
            status="COMPENSATING" if crisis_active else "BUFFERED",
            perceive_ms=4.0,
            llm_ms=round(max(2.0, maestro_elapsed - 4.0), 1),
            harmony_ms=0.0,
            total_ms=maestro_elapsed,
            deadline_ms=round(deadline_ms, 1),
            headroom_ms=round(deadline_ms - maestro_elapsed, 1),
            source="jacamo_bdi",
        )
        await self.broadcast({
            "type": "agent_stage",
            "measure": measure,
            "agent": "maestro",
            "stage": maestro_timing.status,
            "detail": directive,
            "total_ms": maestro_timing.total_ms,
        })

        # Wait for all 4 parallel Jason BDI musician agents strictly within DeadlineGuard window
        musician_results = await self.jacamo_bridge.wait_musicians(
            seq,
            timeout_sec=max(0.28, remaining_deadline_ms / 1000.0),
        )

        all_events: List[ScheduledMidiEvent] = []
        decisions = [maestro_decision]
        timings = [maestro_timing]
        harmony_logs: List[HarmonyCorrectionLog] = []

        for musician in self.musicians:
            res = musician_results.get(musician.agent_id)
            if res is None:
                # Zero-LLM instant (<1 ms) DeadlineGuard fallback when a Jason agent misses the deadline
                evs, dec, tim, h_logs, avg_vel = musician.build_safe_fallback_measure(
                    measure=measure,
                    bpm=bpm,
                    measure_start_offset_ms=start_offset_ms,
                    chords=chords,
                    harmonic_context=harmonic_context,
                    conductor_directive=directive,
                    deadline_ms=remaining_deadline_ms,
                )
                all_events.extend(evs)
                decisions.append(dec)
                timings.append(tim)
                harmony_logs.extend(h_logs)
                self.acoustic_space.update_agent_level(measure, musician.agent_id, avg_vel)
            else:
                all_events.extend(res["events"])
                decisions.append(res["decision"])
                timings.append(res["timing"])
                harmony_logs.extend(res["harmony_logs"])
                self.acoustic_space.update_agent_level(measure, musician.agent_id, res["avg_vel"])

        all_events.sort(key=lambda e: (e.timestamp_ms, e.channel, e.midi))
        self._last_buffered_event_count = len(all_events)

        now_elapsed_ms = self.get_elapsed_ms() if self._server_t0 > 0 else 0.0
        lead_ms = (start_offset_ms - now_elapsed_ms) if self._server_t0 > 0 else (self.PRE_ROLL_LEAD_SEC * 1000.0)
        norms = self.moise.evaluate_norms(measure, is_cadenza, quorum_hold=self.quorum_hold)

        return MeasureBundle(
            engine_mode="jacamo_jvm",
            measure=measure,
            cycle_measure=get_cycle_measure(measure),
            bpm=bpm,
            base_bpm=self.metronome.base_bpm,
            measure_start_offset_ms=round(start_offset_ms, 2),
            measure_duration_ms=round(dur_ms, 2),
            computed_at_server_ms=round(now_elapsed_ms, 1),
            lookahead_lead_ms=round(lead_ms, 1),
            harmonic_context=harmonic_context,
            chords=chords,
            conductor_mood=mood,
            conductor_directive=directive,
            is_cadenza=is_cadenza,
            crisis_active=self.moise.crisis_active,
            faulted_agents=sorted(self.moise.faulted_agents),
            compensation_map=dict(self.moise.compensation_map),
            events=all_events,
            buffered_events_count=len(all_events),
            dynamic_plateau=self.moise.dynamic_plateau,
            quorum_hold=self.quorum_hold,
            healthy_count=self.healthy_instrument_count(),
            rebuffered=replace_start_offset_ms is not None,
            agent_timings=timings,
            decisions=decisions,
            norms_active=norms,
            acoustic_summary=self.acoustic_space.get_summary(measure),
            harmony_logs=harmony_logs,
        )

    async def _compute_measure_via_python(
        self,
        upcoming_m: int,
        deadline_ms: float,
        replace_start_offset_ms: Optional[float] = None,
    ) -> MeasureBundle:
        mood, directive, maestro_decision, maestro_timing = await self.maestro.deliberate(
            measure=upcoming_m,
            deadline_ms=deadline_ms,
            on_stage=self.broadcast,
        )

        if replace_start_offset_ms is not None:
            measure, bpm, start_offset_ms, dur_ms = self.metronome.reallocate_current_measure(replace_start_offset_ms)
        else:
            measure, bpm, start_offset_ms, dur_ms = self.metronome.allocate_next_measure()
        chords = self.sheet_music.get_chords(measure)
        harmonic_context = self.sheet_music.get_harmonic_context(measure)
        is_cadenza = self.sheet_music.is_cadenza(measure) or self.moise.manual_cadenza
        maestro_decision.harmonic_context = harmonic_context

        remaining_deadline = max(300.0, deadline_ms - maestro_timing.total_ms)
        tasks = [
            musician.compute_measure(
                measure=measure,
                bpm=bpm,
                measure_start_offset_ms=start_offset_ms,
                chords=chords,
                harmonic_context=harmonic_context,
                conductor_mood=mood,
                conductor_directive=directive,
                is_cadenza=is_cadenza,
                deadline_ms=remaining_deadline,
                on_stage=self.broadcast,
            )
            for musician in self.musicians
        ]
        results = await asyncio.gather(*tasks)

        all_events: List[ScheduledMidiEvent] = []
        decisions = [maestro_decision]
        timings = [maestro_timing]
        harmony_logs = []

        for musician, (evs, dec, tim, h_logs, avg_vel) in zip(self.musicians, results):
            all_events.extend(evs)
            decisions.append(dec)
            timings.append(tim)
            harmony_logs.extend(h_logs)
            self.acoustic_space.update_agent_level(measure, musician.agent_id, avg_vel)

        all_events.sort(key=lambda e: (e.timestamp_ms, e.channel, e.midi))
        self._last_buffered_event_count = len(all_events)

        now_elapsed_ms = self.get_elapsed_ms() if self._server_t0 > 0 else 0.0
        lead_ms = (start_offset_ms - now_elapsed_ms) if self._server_t0 > 0 else (self.PRE_ROLL_LEAD_SEC * 1000.0)
        norms = self.moise.evaluate_norms(measure, is_cadenza, quorum_hold=self.quorum_hold)

        bundle = MeasureBundle(
            engine_mode="python_mas",
            measure=measure,
            cycle_measure=get_cycle_measure(measure),
            bpm=bpm,
            base_bpm=self.metronome.base_bpm,
            measure_start_offset_ms=round(start_offset_ms, 2),
            measure_duration_ms=round(dur_ms, 2),
            computed_at_server_ms=round(now_elapsed_ms, 1),
            lookahead_lead_ms=round(lead_ms, 1),
            harmonic_context=harmonic_context,
            chords=chords,
            conductor_mood=mood,
            conductor_directive=directive,
            is_cadenza=is_cadenza,
            crisis_active=self.moise.crisis_active,
            faulted_agents=sorted(self.moise.faulted_agents),
            compensation_map=dict(self.moise.compensation_map),
            events=all_events,
            buffered_events_count=len(all_events),
            dynamic_plateau=self.moise.dynamic_plateau,
            quorum_hold=self.quorum_hold,
            healthy_count=self.healthy_instrument_count(),
            rebuffered=replace_start_offset_ms is not None,
            agent_timings=timings,
            decisions=decisions,
            norms_active=norms,
            acoustic_summary=self.acoustic_space.get_summary(measure),
            harmony_logs=harmony_logs,
        )
        self._buffered_bundles[measure] = bundle
        return bundle

    def _build_emergency_fallback_bundle(self, target_measure: int, reason: str = "") -> MeasureBundle:
        """Builds an instant 0 ms safe fallback MeasureBundle so scheduler glitches never trigger KeyError or silence."""
        target_measure = max(1, int(target_measure))
        if target_measure in self.metronome.measure_start_offsets:
            bpm = self.metronome.current_bpm
            start_offset_ms = self.metronome.measure_start_offsets[target_measure]
            dur_ms = self.metronome.measure_durations.get(target_measure, self.metronome.measure_duration_ms(bpm))
        elif self.metronome.current_measure < target_measure:
            bpm = self.metronome.current_bpm
            start_offset_ms = self.metronome.cumulative_offset_ms
            dur_ms = self.metronome.measure_duration_ms(bpm)
            while self.metronome.current_measure < target_measure:
                _, bpm, start_offset_ms, dur_ms = self.metronome.allocate_next_measure()
        else:
            bpm = self.metronome.current_bpm
            dur_ms = self.metronome.measure_duration_ms(bpm)
            start_offset_ms = self.metronome.cumulative_offset_ms
            self.metronome.measure_start_offsets[target_measure] = start_offset_ms
            self.metronome.measure_durations[target_measure] = dur_ms
            self.metronome.cumulative_offset_ms = start_offset_ms + dur_ms

        chords = self.sheet_music.get_chords(target_measure)
        harmonic_context = self.sheet_music.get_harmonic_context(target_measure)
        is_cadenza = False
        directive = (
            f"Emergency 0 ms safe fallback active ({reason[:90]})."
            if reason
            else "Emergency 0 ms safe fallback active."
        )
        prev_acoustic = self.acoustic_space.get_summary(target_measure - 1)
        maestro_decision = AgentDecisionPayload(
            agent="maestro",
            role="Conductor",
            measure=target_measure,
            harmonic_context=harmonic_context,
            conductor_directive=directive,
            acoustic_feedback=prev_acoustic,
            decision=AgentDecisionDetail(
                velocity_adjustment="+0",
                articulation="legato_safe",
                octave_shift=0,
                ornamentation="none",
                reasoning=directive,
            ),
        )
        maestro_timing = AgentTimingMetrics(
            agent="maestro",
            role="Conductor",
            status="FALLBACK_DEADLINE",
            perceive_ms=0.5,
            llm_ms=0.0,
            harmony_ms=0.0,
            total_ms=0.5,
            deadline_ms=round(dur_ms, 1),
            headroom_ms=round(dur_ms - 0.5, 1),
            source="deadline_fallback",
        )

        all_events: List[ScheduledMidiEvent] = []
        decisions = [maestro_decision]
        timings = [maestro_timing]
        harmony_logs: List[HarmonyCorrectionLog] = []
        for musician in self.musicians:
            evs, dec, tim, h_logs, avg_vel = musician.build_safe_fallback_measure(
                measure=target_measure,
                bpm=bpm,
                measure_start_offset_ms=start_offset_ms,
                chords=chords,
                harmonic_context=harmonic_context,
                conductor_directive=directive,
                deadline_ms=dur_ms,
            )
            all_events.extend(evs)
            decisions.append(dec)
            timings.append(tim)
            harmony_logs.extend(h_logs)
            self.acoustic_space.update_agent_level(target_measure, musician.agent_id, avg_vel)

        all_events.sort(key=lambda e: (e.timestamp_ms, e.channel, e.midi))
        self._last_buffered_event_count = len(all_events)
        now_elapsed_ms = self.get_elapsed_ms() if self._server_t0 > 0 else 0.0
        lead_ms = (start_offset_ms - now_elapsed_ms) if self._server_t0 > 0 else (self.PRE_ROLL_LEAD_SEC * 1000.0)
        norms = self.moise.evaluate_norms(target_measure, is_cadenza, quorum_hold=self.quorum_hold)

        bundle = MeasureBundle(
            engine_mode=self.engine_mode,
            measure=target_measure,
            cycle_measure=get_cycle_measure(target_measure),
            bpm=bpm,
            base_bpm=self.metronome.base_bpm,
            measure_start_offset_ms=round(start_offset_ms, 2),
            measure_duration_ms=round(dur_ms, 2),
            computed_at_server_ms=round(now_elapsed_ms, 1),
            lookahead_lead_ms=round(lead_ms, 1),
            harmonic_context=harmonic_context,
            chords=chords,
            conductor_mood="serene",
            conductor_directive=directive,
            is_cadenza=is_cadenza,
            crisis_active=self.moise.crisis_active,
            faulted_agents=sorted(self.moise.faulted_agents),
            compensation_map=dict(self.moise.compensation_map),
            events=all_events,
            buffered_events_count=len(all_events),
            dynamic_plateau=self.moise.dynamic_plateau,
            quorum_hold=self.quorum_hold,
            healthy_count=self.healthy_instrument_count(),
            rebuffered=False,
            agent_timings=timings,
            decisions=decisions,
            norms_active=norms,
            acoustic_summary=self.acoustic_space.get_summary(target_measure),
            harmony_logs=harmony_logs,
        )
        self._buffered_bundles[target_measure] = bundle
        return bundle

    async def _run_loop(self) -> None:
        try:
            consecutive_errors = 0
            initial_window = self.metronome.measure_duration_ms()
            try:
                bundle_1 = await self._compute_next_measure(available_window_ms=max(2200.0, initial_window))
                consecutive_errors = 0
            except asyncio.CancelledError:
                raise
            except JaCaMoRequiredError:
                raise
            except Exception as exc:
                consecutive_errors += 1
                bundle_1 = self._build_emergency_fallback_bundle(1, reason=str(exc))
                await self.broadcast({
                    "type": "system_event",
                    "level": "warn",
                    "title": "Measure Recovery Fallback",
                    "detail": (
                        f"Measure 1 error ({consecutive_errors}/{self.MAX_CONSECUTIVE_ERRORS}): "
                        f"{str(exc)[:140]}. Serving safe 0 ms fallback measure."
                    ),
                })

            self._server_t0 = time.monotonic() + self.PRE_ROLL_LEAD_SEC
            await self.broadcast({
                "type": "session_started",
                "engine_mode": bundle_1.engine_mode,
                "pre_roll_ms": round(self.PRE_ROLL_LEAD_SEC * 1000.0, 1),
                "bpm": bundle_1.bpm,
                "server_monotonic_ms": round(time.monotonic() * 1000.0, 2),
            })
            await self.broadcast(bundle_1.model_dump())

            wait_pre = self._server_t0 - time.monotonic()
            if wait_pre > 0:
                await asyncio.sleep(wait_pre)

            current_playing = 1
            while self.running:
                if self.paused:
                    await self._resume_event.wait()
                    if not self.running:
                        break

                self._playing_measure = current_playing
                playing_bundle = self._buffered_bundles.get(current_playing)
                if playing_bundle is None:
                    playing_bundle = self._build_emergency_fallback_bundle(
                        current_playing, reason="Missing buffered measure"
                    )
                    await self.broadcast({
                        "type": "system_event",
                        "level": "warn",
                        "title": "Measure Recovery Fallback",
                        "detail": (
                            f"Measure {current_playing} missing from buffer — "
                            "generated safe 0 ms fallback bundle to prevent KeyError."
                        ),
                    })

                elapsed_ms = self.get_elapsed_ms()
                next_start_wall = self._server_t0 + (
                    (playing_bundle.measure_start_offset_ms + playing_bundle.measure_duration_ms) / 1000.0
                )

                try:
                    await self.broadcast({
                        "type": "measure_playing",
                        "measure": current_playing,
                        "bpm": playing_bundle.bpm,
                        "engine_mode": playing_bundle.engine_mode,
                        "expected_offset_ms": playing_bundle.measure_start_offset_ms,
                        "server_elapsed_ms": round(elapsed_ms, 2),
                        "buffered_events_count": playing_bundle.buffered_events_count,
                    })

                    # Enforce Ensemble Quorum >= 2 BEFORE allocating Measure N+1 ([SYNC-06 / 9-A])
                    held = await self._wait_for_ensemble_quorum(
                        upcoming_measure=current_playing + 1,
                        wait_current_end_wall=next_start_wall,
                    )
                    if not self.running:
                        break

                    if held:
                        # Quorum just recovered after HOLD: compute Measure N+1 fresh & re-sync client DAC clocks!
                        next_bundle = await self._compute_next_measure(
                            available_window_ms=max(2200.0, self.metronome.measure_duration_ms())
                        )
                        resume_offset_ms = next_bundle.measure_start_offset_ms
                        self._server_t0 = time.monotonic() + self.PRE_ROLL_LEAD_SEC - (resume_offset_ms / 1000.0)
                        await self.broadcast({
                            "type": "session_resumed",
                            "server_elapsed_ms": round(self.get_elapsed_ms(), 2),
                            "playing_measure": next_bundle.measure,
                            "bundles": [next_bundle.model_dump()],
                        })
                        await asyncio.sleep(self.PRE_ROLL_LEAD_SEC)
                    else:
                        handled_fault_ver = self._fault_version
                        remaining_window_ms = max(450.0, (next_start_wall - time.monotonic()) * 1000.0)
                        next_bundle = await self._compute_next_measure(available_window_ms=remaining_window_ms)
                        await self.broadcast(next_bundle.model_dump())

                        quorum_rolled_back = False
                        while self.running:
                            if self.paused:
                                await self._resume_event.wait()
                                if not self.running:
                                    break
                                next_start_wall = self._server_t0 + (
                                    (playing_bundle.measure_start_offset_ms + playing_bundle.measure_duration_ms) / 1000.0
                                )

                            # Option B: Event-Driven Speculative Buffer Invalidation / Pre-emptive Re-Buffer
                            if self._fault_version != handled_fault_ver:
                                handled_fault_ver = self._fault_version
                                if self.maestro_faulted:
                                    # Maestro unwell: let musicians finish their independent halt cascade before freezing
                                    while self.running and self.maestro_faulted and not self.paused:
                                        await asyncio.sleep(0.05)
                                    continue
                                if self.healthy_instrument_count() < self.moise.MIN_ENSEMBLE_QUORUM:
                                    # Quorum breached mid-measure -> cancel speculative N+1 so HOLD activates cleanly after Measure N
                                    cancelled_m = next_bundle.measure
                                    self.metronome.rollback_to_measure(
                                        current_playing,
                                        playing_bundle.measure_start_offset_ms + playing_bundle.measure_duration_ms,
                                    )
                                    self._buffered_bundles.pop(cancelled_m, None)
                                    await self.broadcast({"type": "cancel_measure", "measure": cancelled_m})
                                    quorum_rolled_back = True
                                    break

                                rem_ms = (next_start_wall - time.monotonic()) * 1000.0
                                if rem_ms >= self.PREEMPTIVE_REBUFFER_MIN_MS:
                                    next_bundle = await self._compute_next_measure(
                                        available_window_ms=rem_ms,
                                        replace_measure=(next_bundle.measure, next_bundle.measure_start_offset_ms),
                                    )
                                    await self.broadcast(next_bundle.model_dump())

                            sleep_sec = next_start_wall - time.monotonic()
                            if sleep_sec <= 0:
                                if self.maestro_faulted and not self.paused:
                                    # Do not advance measure while musicians are completing Maestro-halt cascade
                                    await asyncio.sleep(0.05)
                                    continue
                                break
                            self._fault_changed_event.clear()
                            if self._fault_version != handled_fault_ver:
                                continue
                            try:
                                await asyncio.wait_for(self._fault_changed_event.wait(), timeout=min(0.25, sleep_sec))
                            except asyncio.TimeoutError:
                                pass

                        if quorum_rolled_back and self.running:
                            held_after_rb = await self._wait_for_ensemble_quorum(
                                upcoming_measure=current_playing + 1,
                                wait_current_end_wall=next_start_wall,
                            )
                            if not self.running:
                                break
                            next_bundle = await self._compute_next_measure(
                                available_window_ms=max(2200.0, self.metronome.measure_duration_ms())
                            )
                            if held_after_rb:
                                resume_offset_ms = next_bundle.measure_start_offset_ms
                                self._server_t0 = time.monotonic() + self.PRE_ROLL_LEAD_SEC - (resume_offset_ms / 1000.0)
                                await self.broadcast({
                                    "type": "session_resumed",
                                    "server_elapsed_ms": round(self.get_elapsed_ms(), 2),
                                    "playing_measure": next_bundle.measure,
                                    "bundles": [next_bundle.model_dump()],
                                })
                                await asyncio.sleep(self.PRE_ROLL_LEAD_SEC)
                            else:
                                await self.broadcast(next_bundle.model_dump())

                    consecutive_errors = 0

                except asyncio.CancelledError:
                    raise
                except JaCaMoRequiredError:
                    raise
                except Exception as exc:
                    consecutive_errors += 1
                    try:
                        await self.broadcast({
                            "type": "system_event",
                            "level": "warn",
                            "title": "Measure Recovery Fallback",
                            "detail": (
                                f"Measure {current_playing} error ({consecutive_errors}/{self.MAX_CONSECUTIVE_ERRORS}): "
                                f"{str(exc)[:140]}. Serving safe 0 ms fallback."
                            ),
                        })
                    except Exception:
                        pass

                    if consecutive_errors >= self.MAX_CONSECUTIVE_ERRORS:
                        self.running = False
                        try:
                            await self.broadcast({
                                "type": "system_event",
                                "level": "danger",
                                "title": "Scheduler Error",
                                "detail": (
                                    f"Stopped after {consecutive_errors} consecutive measure errors: {str(exc)}"
                                ),
                            })
                        except Exception:
                            pass
                        try:
                            await self.broadcast({"type": "session_stopped"})
                        except Exception:
                            pass
                        break

                    fallback_next = self._build_emergency_fallback_bundle(
                        current_playing + 1, reason=str(exc)
                    )
                    try:
                        await self.broadcast(fallback_next.model_dump())
                    except Exception:
                        pass
                    rem_sec = next_start_wall - time.monotonic()
                    if rem_sec > 0 and self.running:
                        await asyncio.sleep(rem_sec)

                old_key = current_playing - 4
                if old_key in self._buffered_bundles:
                    del self._buffered_bundles[old_key]

                current_playing += 1

        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.running = False
            try:
                await self.broadcast({
                    "type": "system_event",
                    "level": "danger",
                    "title": "Scheduler Error",
                    "detail": str(exc),
                })
            except Exception:
                pass
            try:
                await self.broadcast({"type": "session_stopped"})
            except Exception:
                pass
