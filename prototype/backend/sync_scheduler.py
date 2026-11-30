from __future__ import annotations

import asyncio
import heapq
import time
import uuid
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from .agents import MaestroAgent, MusicianAgent, _parse_vel_delta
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


class LookAheadSyncScheduler:
    """
    Look-Ahead Measure Buffering & Timestamped MIDI Priority Queue Engine.
    Dual-Mode Architecture:
      - JaCaMo 1.3.1 JVM Mode (when real JaCaMo Jason/CArtAgO/Moise+ is connected via /api/jacamo/*)
      - Standalone Python MAS Mode (automatic seamless fallback when JaCaMo JVM is not running)
    """

    SAFETY_MARGIN_MS = 240.0
    PRE_ROLL_LEAD_SEC = 0.40

    def __init__(self, broadcast: BroadcastFn) -> None:
        self.broadcast = broadcast

        self.metronome = MetronomeArtifact(initial_bpm=72.0)
        self.sheet_music = SheetMusicArtifact("Pachelbel - Canon in D")
        self.acoustic_space = AcousticSpaceArtifact()
        self.moise = MoiseOrganization()
        self.harmony_guardian = HarmonyGuardian()
        self.llm = LLMInterpreter()
        self.jacamo_bridge = JaCaMoBridge()

        self.maestro = MaestroAgent(self.metronome, self.acoustic_space, self.moise)
        self.musicians: List[MusicianAgent] = [
            MusicianAgent(
                "violin_1", "Concertmaster",
                self.sheet_music, self.acoustic_space, self.moise, self.harmony_guardian, self.llm,
            ),
            MusicianAgent(
                "violin_2", "SectionLeader",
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

        self.priority_queue: List[Tuple[float, int, ScheduledMidiEvent]] = []
        self._pq_seq: int = 0

        self.running: bool = False
        self.auto_chaos_m12: bool = False
        self._task: Optional[asyncio.Task[None]] = None
        self._server_t0: float = 0.0
        self._playing_measure: int = 0
        self._buffered_bundles: Dict[int, MeasureBundle] = {}

    @property
    def engine_mode(self) -> str:
        return "jacamo_jvm" if self.jacamo_bridge.is_connected else "python_mas"

    def get_status(self) -> Dict[str, Any]:
        elapsed_ms = (time.monotonic() - self._server_t0) * 1000.0 if self.running else 0.0
        return {
            "type": "state_snapshot",
            "running": self.running,
            "engine_mode": self.engine_mode,
            "jacamo_connected": self.jacamo_bridge.is_connected,
            "jacamo_info": self.jacamo_bridge.engine_info,
            "playing_measure": self._playing_measure,
            "buffered_measure": self.metronome.current_measure,
            "bpm": self.metronome.current_bpm,
            "base_bpm": self.metronome.base_bpm,
            "elapsed_ms": round(elapsed_ms, 1),
            "simulated_latency_ms": self.llm.simulated_latency_ms,
            "use_ollama": self.llm.use_ollama,
            "ollama_model": self.llm.ollama_model,
            "harmony_engine": self.harmony_guardian.engine_name,
            "crisis_active": self.moise.crisis_active,
            "faulted_agents": sorted(self.moise.faulted_agents),
            "compensation_map": dict(self.moise.compensation_map),
            "auto_chaos_m12": self.auto_chaos_m12,
            "manual_cadenza": self.moise.manual_cadenza,
            "priority_queue_size": len(self.priority_queue),
        }

    async def start(self, bpm: Optional[float] = None) -> None:
        if self.running:
            await self.stop()

        self.metronome.reset(bpm=bpm if bpm is not None else self.metronome.base_bpm)
        self.acoustic_space.reset()
        self.moise.reset()
        self.priority_queue.clear()
        self._buffered_bundles.clear()
        self._pq_seq = 0
        self._playing_measure = 0
        self.running = True

        self._task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        self.running = False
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

    async def set_latency(self, latency_ms: int, use_ollama: Optional[bool] = None) -> None:
        self.llm.configure(simulated_latency_ms=latency_ms, use_ollama=use_ollama)
        await self.broadcast({
            "type": "control_ack",
            "action": "set_latency",
            "simulated_latency_ms": self.llm.simulated_latency_ms,
            "use_ollama": self.llm.use_ollama,
            "message": f"LLMInterpreter latency set to {self.llm.simulated_latency_ms} ms.",
        })

    async def inject_agent_fault(self, agent: str, enabled: bool) -> None:
        if agent not in self.moise.VALID_INSTRUMENTS:
            return
        label = AGENT_DISPLAY_NAMES.get(agent, agent)
        if enabled:
            self.moise.inject_fault(agent)
            msg = f"Fault injected into {label}: will publish velocity=0 to AcousticSpaceArtifact on next measure, triggering Moise+ compensate_failure."
        else:
            self.moise.heal_fault(agent)
            msg = f"{label} repaired — rejoining orchestra on the next buffered measure."

        await self.broadcast({
            "type": "control_ack",
            "action": "agent_fault",
            "agent": agent,
            "enabled": enabled,
            "faulted_agents": sorted(self.moise.faulted_agents),
            "message": msg,
        })

    async def heal_all_faults(self) -> None:
        self.moise.faulted_agents.clear()
        await self.broadcast({
            "type": "control_ack",
            "action": "agent_fault",
            "faulted_agents": [],
            "message": "All instrument agents repaired — returning to full ensemble.",
        })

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
                ),
                timeout=budget_sec,
            )
            src_tag = "jacamo_ollama" if source == "ollama" else "jacamo_bdi"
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
        ctx = self.jacamo_bridge.get_measure_context(seq)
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

        detail = AgentDecisionDetail(
            velocity_adjustment=str(payload.get("velocity_adjustment", "+0")),
            articulation=str(payload.get("articulation", "legato")),
            octave_shift=int(payload.get("octave_shift", 0)),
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

        # Apply score + compensation + HarmonyGuardian validation
        t_h0 = time.perf_counter()
        base_notes, extra_comp_notes = musician._build_compensation_notes(measure, comp_targets, chords)
        vel_obl = self.moise.get_velocity_obligation(measure)
        vel_delta = _parse_vel_delta(detail.velocity_adjustment)
        if vel_obl > 0 and vel_delta < vel_obl:
            vel_delta = vel_obl
        elif vel_obl < 0 and vel_delta > vel_obl:
            vel_delta = vel_obl

        can_ornament = self.moise.can_ornament(agent_id, is_cadenza)
        working_notes: List[Tuple[NoteSpec, bool, Optional[str]]] = [(n, False, None) for n in base_notes]
        for cn, missing_agent in extra_comp_notes:
            working_notes.append((cn, False, missing_agent))

        if can_ornament and detail.ornamentation != "none" and working_notes:
            anchor = working_notes[-1][0]
            orn_beat = 3.5 if detail.ornamentation == "passing_tone_on_beat_4" else 1.5
            candidate_midi = anchor.midi + (1 if measure % 2 == 1 else 2)
            working_notes.append(
                (
                    NoteSpec(
                        beat=orn_beat,
                        duration_beats=0.45,
                        midi=min(91, candidate_midi),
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
            shifted_midi = max(31, min(93, note.midi + (detail.octave_shift * 12)))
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
            final_vel = max(28, min(122, note.velocity + vel_delta + (8 if is_comp else 0)))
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

    # ==================== CORE PRIORITY QUEUE & LOOK-AHEAD LOOP ====================

    def _enqueue_events(self, events: List[ScheduledMidiEvent]) -> None:
        for ev in events:
            self._pq_seq += 1
            heapq.heappush(self.priority_queue, (ev.timestamp_ms, self._pq_seq, ev))

    def _prune_played_events(self, elapsed_ms: float) -> None:
        while self.priority_queue and self.priority_queue[0][0] < elapsed_ms - 120.0:
            heapq.heappop(self.priority_queue)

    async def _compute_next_measure(self, available_window_ms: float) -> MeasureBundle:
        upcoming_m = self.metronome.current_measure + 1
        if self.auto_chaos_m12 and upcoming_m == 12 and "violin_1" not in self.moise.faulted_agents:
            self.moise.inject_fault("violin_1")
            await self.broadcast({
                "type": "system_event",
                "level": "danger",
                "title": "Measure 12 Chaos Scenario",
                "detail": "Violin1Agent string snapped. AcousticSpaceArtifact detection & PianoAgent compensation trigger on Measure 13.",
            })

        deadline_ms = max(450.0, available_window_ms - self.SAFETY_MARGIN_MS)

        await self.broadcast({
            "type": "lookahead_started",
            "measure": upcoming_m,
            "deadline_ms": round(deadline_ms, 1),
            "window_ms": round(available_window_ms, 1),
            "engine_mode": self.engine_mode,
        })

        # Route to Real JaCaMo 1.3.1 JVM if connected!
        if self.jacamo_bridge.is_connected:
            bundle = await self._compute_measure_via_jacamo(upcoming_m, deadline_ms)
            if bundle is not None:
                self._buffered_bundles[bundle.measure] = bundle
                return bundle

        # Standalone Python MAS path (zero breakage fallback)
        return await self._compute_measure_via_python(upcoming_m, deadline_ms)

    async def _compute_measure_via_jacamo(self, upcoming_m: int, deadline_ms: float) -> Optional[MeasureBundle]:
        harmonic_context = self.sheet_music.get_harmonic_context(upcoming_m)
        is_cadenza = self.sheet_music.is_cadenza(upcoming_m) or self.moise.manual_cadenza

        # Effective forced directive for JaCaMo maestro.asl
        forced_dir = self.moise.forced_directive
        if forced_dir is None:
            if self.moise.crescendo_until_measure is not None and upcoming_m <= self.moise.crescendo_until_measure:
                forced_dir = "crescendo"
            elif self.moise.diminuendo_until_measure is not None and upcoming_m <= self.moise.diminuendo_until_measure:
                forced_dir = "diminuendo"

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
            self.moise.crescendo_until_measure = upcoming_m + 1
        self.acoustic_space.set_directive(mood, directive)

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

        # Wait for all 4 parallel Jason BDI musician agents within DeadlineGuard window
        musician_results = await self.jacamo_bridge.wait_musicians(
            seq,
            timeout_sec=max(0.30, (remaining_deadline_ms + 80.0) / 1000.0),
        )

        all_events: List[ScheduledMidiEvent] = []
        decisions = [maestro_decision]
        timings = [maestro_timing]
        harmony_logs: List[HarmonyCorrectionLog] = []

        for musician in self.musicians:
            res = musician_results.get(musician.agent_id)
            if res is None:
                # DeadlineGuard fallback if a specific Jason agent missed the deadline
                evs, dec, tim, h_logs, avg_vel = await musician.compute_measure(
                    measure=measure,
                    bpm=bpm,
                    measure_start_offset_ms=start_offset_ms,
                    chords=chords,
                    harmonic_context=harmonic_context,
                    conductor_mood=mood,
                    conductor_directive=directive,
                    is_cadenza=is_cadenza,
                    deadline_ms=160.0,
                    on_stage=None,
                )
                tim.status = "FALLBACK_DEADLINE"
                tim.source = "deadline_fallback"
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
        self._enqueue_events(all_events)

        now_elapsed_ms = (time.monotonic() - self._server_t0) * 1000.0 if self._server_t0 > 0 else 0.0
        self._prune_played_events(now_elapsed_ms)

        lead_ms = (start_offset_ms - now_elapsed_ms) if self._server_t0 > 0 else (self.PRE_ROLL_LEAD_SEC * 1000.0)
        norms = self.moise.evaluate_norms(measure, is_cadenza)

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
            priority_queue_size=len(self.priority_queue),
            agent_timings=timings,
            decisions=decisions,
            norms_active=norms,
            acoustic_summary=self.acoustic_space.get_summary(measure),
            harmony_logs=harmony_logs,
        )

    async def _compute_measure_via_python(self, upcoming_m: int, deadline_ms: float) -> MeasureBundle:
        mood, directive, maestro_decision, maestro_timing = await self.maestro.deliberate(
            measure=upcoming_m,
            deadline_ms=deadline_ms,
            on_stage=self.broadcast,
        )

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
        self._enqueue_events(all_events)

        now_elapsed_ms = (time.monotonic() - self._server_t0) * 1000.0 if self._server_t0 > 0 else 0.0
        self._prune_played_events(now_elapsed_ms)

        lead_ms = (start_offset_ms - now_elapsed_ms) if self._server_t0 > 0 else (self.PRE_ROLL_LEAD_SEC * 1000.0)
        norms = self.moise.evaluate_norms(measure, is_cadenza)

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
            priority_queue_size=len(self.priority_queue),
            agent_timings=timings,
            decisions=decisions,
            norms_active=norms,
            acoustic_summary=self.acoustic_space.get_summary(measure),
            harmony_logs=harmony_logs,
        )
        self._buffered_bundles[measure] = bundle
        return bundle

    async def _run_loop(self) -> None:
        try:
            initial_window = self.metronome.measure_duration_ms()
            bundle_1 = await self._compute_next_measure(available_window_ms=max(2200.0, initial_window))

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
                self._playing_measure = current_playing
                playing_bundle = self._buffered_bundles[current_playing]
                elapsed_ms = (time.monotonic() - self._server_t0) * 1000.0
                self._prune_played_events(elapsed_ms)

                await self.broadcast({
                    "type": "measure_playing",
                    "measure": current_playing,
                    "bpm": playing_bundle.bpm,
                    "engine_mode": playing_bundle.engine_mode,
                    "expected_offset_ms": playing_bundle.measure_start_offset_ms,
                    "server_elapsed_ms": round(elapsed_ms, 2),
                    "priority_queue_size": len(self.priority_queue),
                })

                next_start_wall = self._server_t0 + (
                    (playing_bundle.measure_start_offset_ms + playing_bundle.measure_duration_ms) / 1000.0
                )
                remaining_window_ms = max(450.0, (next_start_wall - time.monotonic()) * 1000.0)

                next_bundle = await self._compute_next_measure(available_window_ms=remaining_window_ms)
                await self.broadcast(next_bundle.model_dump())

                sleep_sec = next_start_wall - time.monotonic()
                if sleep_sec > 0:
                    await asyncio.sleep(sleep_sec)

                old_key = current_playing - 4
                if old_key in self._buffered_bundles:
                    del self._buffered_bundles[old_key]

                current_playing += 1

        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.running = False
            await self.broadcast({
                "type": "system_event",
                "level": "danger",
                "title": "Scheduler Error",
                "detail": str(exc),
            })
