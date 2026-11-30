from __future__ import annotations

import asyncio
import heapq
import time
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from .agents import MaestroAgent, MusicianAgent
from .artifacts import AcousticSpaceArtifact, MetronomeArtifact, SheetMusicArtifact
from .harmony_guardian import HarmonyGuardian
from .llm_interpreter import LLMInterpreter
from .models import MeasureBundle, ScheduledMidiEvent
from .moise_org import AGENT_DISPLAY_NAMES, MoiseOrganization
from .score_canon_d import get_cycle_measure

BroadcastFn = Callable[[Dict[str, Any]], Awaitable[None]]


class LookAheadSyncScheduler:
    """
    Look-Ahead Measure Buffering & Timestamped MIDI Priority Queue Engine.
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

        self.priority_queue: List[Tuple[float, int, ScheduledMidiEvent]] = []
        self._pq_seq: int = 0

        self.running: bool = False
        self.auto_chaos_m12: bool = False
        self._task: Optional[asyncio.Task[None]] = None
        self._server_t0: float = 0.0
        self._playing_measure: int = 0
        self._buffered_bundles: Dict[int, MeasureBundle] = {}

    def get_status(self) -> Dict[str, Any]:
        elapsed_ms = (time.monotonic() - self._server_t0) * 1000.0 if self.running else 0.0
        return {
            "type": "state_snapshot",
            "running": self.running,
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
        })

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
