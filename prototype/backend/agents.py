from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set, Tuple

from .artifacts import AcousticSpaceArtifact, MetronomeArtifact, SheetMusicArtifact
from .harmony_guardian import HarmonyGuardian
from .llm_interpreter import LLMInterpreter
from .models import (
    AgentDecisionDetail,
    AgentDecisionPayload,
    AgentTimingMetrics,
    ChordSpec,
    HarmonyCorrectionLog,
    NoteSpec,
    ScheduledMidiEvent,
)
from .moise_org import AGENT_DISPLAY_NAMES, MoiseOrganization
from .score_canon_d import INSTRUMENT_CHANNELS, get_cycle_measure, midi_to_name

StageCallback = Callable[[Dict[str, Any]], Awaitable[None]]

FAULT_REASON_MAP: Dict[str, str] = {
    "violin_1": "Fault injected: Violin1Agent string snapped — publishing velocity=0 to AcousticSpaceArtifact.",
    "violin_2": "Fault injected: Violin2Agent bow failure — publishing velocity=0 to AcousticSpaceArtifact.",
    "piano": "Fault injected: PianoAgent damper/key lock — publishing velocity=0 to AcousticSpaceArtifact.",
    "cello": "Fault injected: CelloAgent bass string snapped — publishing velocity=0 to AcousticSpaceArtifact.",
}


def _parse_vel_delta(val: str) -> int:
    try:
        return max(-30, min(35, int(val.replace("+", "").strip())))
    except Exception:
        return 0


class MaestroAgent:
    """
    MaestroAgent (Role: Conductor · OrchestraGroup).
    Observes AcousticSpaceArtifact across all 4 instrument agents, updates MetronomeArtifact,
    and activates Moise+ directives & compensate_failure plans.
    """

    def __init__(
        self,
        metronome: MetronomeArtifact,
        acoustic_space: AcousticSpaceArtifact,
        moise: MoiseOrganization,
    ) -> None:
        self.agent_id = "maestro"
        self.role = "Conductor"
        self.metronome = metronome
        self.acoustic_space = acoustic_space
        self.moise = moise

    async def deliberate(
        self,
        measure: int,
        deadline_ms: float,
        on_stage: Optional[StageCallback] = None,
    ) -> Tuple[str, str, AgentDecisionPayload, AgentTimingMetrics]:
        t0 = time.perf_counter()
        if on_stage:
            await on_stage({
                "type": "agent_stage",
                "measure": measure,
                "agent": self.agent_id,
                "stage": "PERCEIVING",
                "detail": f"Observing AcousticSpaceArtifact(measure {measure - 1})...",
            })

        prev_acoustic = self.acoustic_space.get_summary(measure - 1)
        t_perceive = (time.perf_counter() - t0) * 1000.0

        t_llm_start = time.perf_counter()
        await asyncio.sleep(0.05)

        silent_agents: Set[str] = set()
        if measure > 1:
            for inst in ("violin_1", "violin_2", "piano", "cello"):
                if prev_acoustic.get(inst, 0) == 0:
                    silent_agents.add(inst)

        cm = get_cycle_measure(measure)
        mood = "serene"
        directive = "Maintain steady baroque phrasing and ensemble balance."
        reasoning_parts: List[str] = []

        if silent_agents:
            plan = self.moise.resolve_compensation_plan(silent_agents)
            self.moise.crisis_active = True
            if self.moise.crisis_started_measure is None:
                self.moise.crisis_started_measure = measure

            tempo_factor = 0.96 if len(silent_agents) == 1 else 0.93
            target_bpm = round(self.metronome.base_bpm * tempo_factor, 1)
            self.metronome.set_bpm(target_bpm, update_base=False)

            missing_str = ", ".join(AGENT_DISPLAY_NAMES[a] for a in sorted(silent_agents))
            if plan:
                plan_desc = "; ".join(
                    f"{AGENT_DISPLAY_NAMES[h]} covers {AGENT_DISPLAY_NAMES[m]}"
                    for m, h in plan.items()
                )
                directive = f"Crisis Recovery ({missing_str} silent): {plan_desc}. MetronomeArtifact set to {target_bpm} BPM."
                reasoning_parts.append(
                    f"Detected velocity=0 for {missing_str} in AcousticSpaceArtifact. "
                    f"Activated Moise+ compensate_failure ({plan_desc}) and reduced MetronomeArtifact to {target_bpm} BPM."
                )
            else:
                directive = f"All instrument agents offline ({missing_str}). Standing by until recovery."
                reasoning_parts.append("No healthy agents available to take over missing voices.")
            mood = "crisis_recovery"

        elif self.moise.crisis_active and not self.moise.faulted_agents:
            self.moise.crisis_active = False
            self.moise.crisis_started_measure = None
            self.moise.compensation_map.clear()
            restored = self.metronome.set_bpm(self.metronome.base_bpm, update_base=False)
            mood = "serene"
            directive = f"All instrument agents recovered — restored base score and MetronomeArtifact ({restored} BPM)."
            reasoning_parts.append("AcousticSpaceArtifact normalized; deactivated Moise+ compensate_failure.")

        elif self.moise.forced_directive == "normal":
            mood = "serene"
            directive = "Return to balanced baroque phrasing."
            reasoning_parts.append("MaestroAgent cleared dynamic directives.")
            self.moise.forced_directive = None

        elif self.moise.forced_directive == "crescendo" or (
            self.moise.crescendo_until_measure is not None and measure <= self.moise.crescendo_until_measure
        ):
            mood = "crescendo"
            directive = "Crescendo obligation: increase velocity by at least +15 over the next 2 measures."
            reasoning_parts.append("Moise+ n_crescendo_obey obligation active.")
            self.moise.forced_directive = None

        elif self.moise.forced_directive == "diminuendo" or (
            self.moise.diminuendo_until_measure is not None and measure <= self.moise.diminuendo_until_measure
        ):
            mood = "diminuendo"
            directive = "Diminuendo obligation: taper dynamics gently over the next 2 measures."
            reasoning_parts.append("Moise+ n_diminuendo_obey obligation active.")
            self.moise.forced_directive = None

        elif self.moise.forced_directive == "dramatic" or cm in (13, 14):
            mood = "dramatic"
            directive = "Build dramatic tension with passionate articulation and heightened dynamics."
            reasoning_parts.append("Dramatic climax interpretation issued.")
            if self.moise.forced_directive == "dramatic":
                self.moise.forced_directive = None

        elif cm in (15, 16) or self.moise.manual_cadenza:
            mood = "cadenza"
            directive = "Cadenza window open: Concertmaster (Violin1Agent) permitted to add ornamentations."
            reasoning_parts.append("Moise+ n_cadenza_perm permission granted to Violin1Agent.")

        elif cm == 8:
            self.moise.trigger_crescendo(measure)
            mood = "crescendo"
            directive = "Measure 8 transition: begin 2-measure crescendo (+15 velocity obligation)."
            reasoning_parts.append("Scheduled variation transition crescendo triggered.")

        else:
            reasoning_parts.append(
                f"AcousticSpaceArtifact balanced (V1:{prev_acoustic.get('violin_1', 0)}, "
                f"V2:{prev_acoustic.get('violin_2', 0)}, P:{prev_acoustic.get('piano', 0)}, "
                f"C:{prev_acoustic.get('cello', 0)})."
            )

        self.acoustic_space.set_directive(mood, directive)
        t_llm = (time.perf_counter() - t_llm_start) * 1000.0
        total_ms = (time.perf_counter() - t0) * 1000.0

        decision_payload = AgentDecisionPayload(
            agent=self.agent_id,
            role=self.role,
            measure=measure,
            harmonic_context="",
            conductor_directive=directive,
            acoustic_feedback=prev_acoustic,
            decision=AgentDecisionDetail(
                velocity_adjustment="+0",
                articulation=mood,
                octave_shift=0,
                ornamentation="none",
                reasoning=" ".join(reasoning_parts),
            ),
        )
        timing = AgentTimingMetrics(
            agent=self.agent_id,
            role=self.role,
            status="COMPENSATING" if self.moise.crisis_active else "BUFFERED",
            perceive_ms=round(t_perceive, 1),
            llm_ms=round(t_llm, 1),
            harmony_ms=0.0,
            total_ms=round(total_ms, 1),
            deadline_ms=round(deadline_ms, 1),
            headroom_ms=round(deadline_ms - total_ms, 1),
            source="constrained_ai",
        )

        if on_stage:
            await on_stage({
                "type": "agent_stage",
                "measure": measure,
                "agent": self.agent_id,
                "stage": timing.status,
                "detail": directive,
                "total_ms": timing.total_ms,
            })

        return mood, directive, decision_payload, timing


class MusicianAgent:
    """
    Autonomous BDI Musician Agent (Violin1Agent, Violin2Agent, PianoAgent, CelloAgent).
    """

    def __init__(
        self,
        agent_id: str,
        role: str,
        sheet_music: SheetMusicArtifact,
        acoustic_space: AcousticSpaceArtifact,
        moise: MoiseOrganization,
        harmony_guardian: HarmonyGuardian,
        llm: LLMInterpreter,
    ) -> None:
        self.agent_id = agent_id
        self.role = role
        self.channel = INSTRUMENT_CHANNELS[agent_id]
        self.sheet_music = sheet_music
        self.acoustic_space = acoustic_space
        self.moise = moise
        self.harmony_guardian = harmony_guardian
        self.llm = llm

    def _build_compensation_notes(
        self,
        measure: int,
        compensating_targets: List[str],
        chords: List[ChordSpec],
    ) -> Tuple[List[NoteSpec], List[Tuple[NoteSpec, str]]]:
        simplify_piano = (self.agent_id == "piano") and ("violin_1" in compensating_targets)
        base_notes = self.sheet_music.get_part(
            self.agent_id,
            measure,
            simplified_piano=simplify_piano,
        )
        extras: List[Tuple[NoteSpec, str]] = []

        for missing in compensating_targets:
            if self.agent_id == "piano":
                if missing == "violin_1":
                    for n in self.sheet_music.get_part("violin_1", measure):
                        extras.append((n, "violin_1"))
                elif missing == "cello":
                    for n in self.sheet_music.get_part("cello", measure):
                        extras.append((NoteSpec(beat=n.beat, duration_beats=n.duration_beats, midi=max(33, n.midi - 12), velocity=min(100, n.velocity + 8)), "cello"))
                        extras.append((NoteSpec(beat=n.beat, duration_beats=n.duration_beats, midi=n.midi, velocity=min(98, n.velocity + 4)), "cello"))
                elif missing == "violin_2":
                    for n in self.sheet_music.get_part("violin_2", measure):
                        extras.append((n, "violin_2"))

            elif self.agent_id == "violin_2":
                if missing == "violin_1":
                    base_notes = []
                    for n in self.sheet_music.get_part("violin_1", measure):
                        extras.append((n, "violin_1"))
                elif missing == "cello":
                    for n in self.sheet_music.get_part("cello", measure):
                        extras.append((NoteSpec(beat=n.beat, duration_beats=n.duration_beats, midi=n.midi + 12, velocity=78), "cello"))
                elif missing == "piano":
                    for chord in chords:
                        chord_tone = 60 + chord.pitch_classes[1]
                        extras.append((NoteSpec(beat=chord.beat + 0.5, duration_beats=1.4, midi=chord_tone, velocity=72), "piano"))

            elif self.agent_id == "cello":
                if missing == "piano":
                    cello_base = self.sheet_music.get_part("cello", measure)
                    for n in cello_base:
                        extras.append((NoteSpec(beat=n.beat + 0.5, duration_beats=0.48, midi=n.midi + 7, velocity=74), "piano"))
                        extras.append((NoteSpec(beat=n.beat + 1.0, duration_beats=0.85, midi=n.midi + 12, velocity=76), "piano"))

            elif self.agent_id == "violin_1":
                if missing == "violin_2":
                    for n in self.sheet_music.get_part("violin_2", measure):
                        if n.beat in (0.0, 2.0):
                            extras.append((NoteSpec(beat=n.beat, duration_beats=n.duration_beats, midi=n.midi, velocity=68), "violin_2"))

        return base_notes, extras

    async def compute_measure(
        self,
        measure: int,
        bpm: float,
        measure_start_offset_ms: float,
        chords: List[ChordSpec],
        harmonic_context: str,
        conductor_mood: str,
        conductor_directive: str,
        is_cadenza: bool,
        deadline_ms: float,
        on_stage: Optional[StageCallback] = None,
    ) -> Tuple[
        List[ScheduledMidiEvent],
        AgentDecisionPayload,
        AgentTimingMetrics,
        List[HarmonyCorrectionLog],
        int,
    ]:
        t0 = time.perf_counter()
        prev_acoustic = self.acoustic_space.get_summary(measure - 1)
        beat_ms = (60.0 / bpm) * 1000.0

        if self.agent_id in self.moise.faulted_agents:
            total_ms = round((time.perf_counter() - t0) * 1000.0 + 3.0, 1)
            fault_reason = FAULT_REASON_MAP.get(self.agent_id, "Agent faulted — silent.")
            decision = AgentDecisionPayload(
                agent=self.agent_id,
                role=self.role,
                measure=measure,
                harmonic_context=harmonic_context,
                conductor_directive=conductor_directive,
                acoustic_feedback=prev_acoustic,
                decision=AgentDecisionDetail(
                    velocity_adjustment="-100",
                    articulation="silent_fault",
                    octave_shift=0,
                    ornamentation="none",
                    reasoning=fault_reason,
                ),
            )
            timing = AgentTimingMetrics(
                agent=self.agent_id,
                role=self.role,
                status="FAULT_SILENT",
                perceive_ms=2.0,
                llm_ms=0.0,
                harmony_ms=0.0,
                total_ms=total_ms,
                deadline_ms=round(deadline_ms, 1),
                headroom_ms=round(deadline_ms - total_ms, 1),
                source="fault",
            )
            if on_stage:
                await on_stage({
                    "type": "agent_stage",
                    "measure": measure,
                    "agent": self.agent_id,
                    "stage": "FAULT_SILENT",
                    "detail": "Faulted (velocity=0)",
                    "total_ms": total_ms,
                })
            return [], decision, timing, [], 0

        if on_stage:
            await on_stage({
                "type": "agent_stage",
                "measure": measure,
                "agent": self.agent_id,
                "stage": "PERCEIVING",
                "detail": "Reading SheetMusicArtifact & AcousticSpaceArtifact...",
            })

        compensating_targets = self.moise.get_compensation_targets_for(self.agent_id)
        base_notes, extra_comp_notes = self._build_compensation_notes(measure, compensating_targets, chords)

        velocity_obligation = self.moise.get_velocity_obligation(measure)
        can_ornament = self.moise.can_ornament(self.agent_id, is_cadenza)
        t_perceive = (time.perf_counter() - t0) * 1000.0

        if on_stage:
            await on_stage({
                "type": "agent_stage",
                "measure": measure,
                "agent": self.agent_id,
                "stage": "LLM_THINKING",
                "detail": "Consulting LLMInterpreter...",
            })

        t_llm_start = time.perf_counter()
        remaining_budget_sec = max(0.15, (deadline_ms - t_perceive - 60.0) / 1000.0)
        timed_out = False
        source = "constrained_ai"
        try:
            detail, source = await asyncio.wait_for(
                self.llm.interpret(
                    agent=self.agent_id,
                    role=self.role,
                    measure=measure,
                    harmonic_context=harmonic_context,
                    conductor_mood=conductor_mood,
                    conductor_directive=conductor_directive,
                    acoustic_feedback=prev_acoustic,
                    velocity_obligation=velocity_obligation,
                    can_ornament=can_ornament,
                    compensating_targets=compensating_targets,
                ),
                timeout=remaining_budget_sec,
            )
        except asyncio.TimeoutError:
            timed_out = True
            source = "deadline_fallback"
            sign = "+" if velocity_obligation >= 0 else ""
            detail = AgentDecisionDetail(
                velocity_adjustment=f"{sign}{velocity_obligation}",
                articulation="legato_safe",
                octave_shift=0,
                ornamentation="none",
                reasoning=(
                    f"DeadlineGuard triggered ({round(deadline_ms)} ms limit exceeded): "
                    "committed safe SheetMusicArtifact base notes on time to preserve zero-glitch sync."
                ),
            )
        t_llm = (time.perf_counter() - t_llm_start) * 1000.0

        if on_stage:
            await on_stage({
                "type": "agent_stage",
                "measure": measure,
                "agent": self.agent_id,
                "stage": "HARMONY_CHECK",
                "detail": "Validating via HarmonyGuardian...",
            })

        t_harm_start = time.perf_counter()
        vel_delta = _parse_vel_delta(detail.velocity_adjustment)
        if velocity_obligation > 0 and vel_delta < velocity_obligation:
            vel_delta = velocity_obligation
        elif velocity_obligation < 0 and vel_delta > velocity_obligation:
            vel_delta = velocity_obligation

        harmony_logs: List[HarmonyCorrectionLog] = []
        scheduled_events: List[ScheduledMidiEvent] = []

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

        velocities_used: List[int] = []
        for note, is_orn, comp_for in working_notes:
            shifted_midi = max(31, min(93, note.midi + (detail.octave_shift * 12)))
            validated_midi, h_log = self.harmony_guardian.validate_note(
                measure=measure,
                agent=self.agent_id,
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

            ts_ms = measure_start_offset_ms + (note.beat * beat_ms)
            dur_ms = max(90.0, note.duration_beats * beat_ms * art_dur_mult)

            scheduled_events.append(
                ScheduledMidiEvent(
                    event_id=f"m{measure}-{self.agent_id}-{uuid.uuid4().hex[:6]}",
                    timestamp_ms=round(ts_ms, 2),
                    end_timestamp_ms=round(ts_ms + dur_ms, 2),
                    measure=measure,
                    beat=note.beat,
                    duration_ms=round(dur_ms, 2),
                    channel=self.channel,
                    agent=self.agent_id,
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

        t_harm = (time.perf_counter() - t_harm_start) * 1000.0
        total_ms = (time.perf_counter() - t0) * 1000.0

        status = "FALLBACK_DEADLINE" if timed_out else ("COMPENSATING" if compensating_targets else "BUFFERED")
        avg_vel = int(round(sum(velocities_used) / len(velocities_used))) if velocities_used else 0

        decision_payload = AgentDecisionPayload(
            agent=self.agent_id,
            role=self.role,
            measure=measure,
            harmonic_context=harmonic_context,
            conductor_directive=conductor_directive,
            acoustic_feedback=prev_acoustic,
            decision=detail,
        )
        timing = AgentTimingMetrics(
            agent=self.agent_id,
            role=self.role,
            status=status,
            perceive_ms=round(t_perceive, 1),
            llm_ms=round(t_llm, 1),
            harmony_ms=round(t_harm, 2),
            total_ms=round(total_ms, 1),
            deadline_ms=round(deadline_ms, 1),
            headroom_ms=round(deadline_ms - total_ms, 1),
            source=source,
        )

        if on_stage:
            await on_stage({
                "type": "agent_stage",
                "measure": measure,
                "agent": self.agent_id,
                "stage": status,
                "detail": f"{len(scheduled_events)} notes buffered ({round(total_ms)} ms)",
                "total_ms": timing.total_ms,
                "headroom_ms": timing.headroom_ms,
            })

        return scheduled_events, decision_payload, timing, harmony_logs, avg_vel
