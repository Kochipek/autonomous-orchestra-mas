from __future__ import annotations

import asyncio
import time
import pytest
from pydantic import ValidationError

from pathlib import Path
import itertools
from prototype.backend.agents import (
    MaestroAgent,
    MusicianAgent,
    fold_to_instrument_range,
    select_ornament_anchor,
)
from prototype.backend.artifacts import AcousticSpaceArtifact, MetronomeArtifact, SheetMusicArtifact
from prototype.backend.harmony_guardian import HarmonyGuardian
from prototype.backend.jacamo_bridge import JaCaMoBridge
from prototype.backend.llm_interpreter import (
    LLMInterpreter,
    LLMOutputValidator,
    LLMValidationResult,
    validate_and_sanitize_decision,
)
from prototype.backend.main import SessionHub, app
from prototype.backend.models import (
    AgentDecisionDetail,
    JaCaMoMaestroDecisionRequest,
    NoteSpec,
    ScheduledMidiEvent,
)
from prototype.backend.moise_org import MoiseOrganization
from prototype.backend.score_canon_d import get_chords_for_measure
from prototype.backend.sync_scheduler import LookAheadSyncScheduler


def _build_stack():
    metronome = MetronomeArtifact(initial_bpm=72.0)
    sheet = SheetMusicArtifact()
    acoustic = AcousticSpaceArtifact()
    moise = MoiseOrganization()
    hg = HarmonyGuardian()
    llm = LLMInterpreter(random_seed=42)
    llm.configure(simulated_latency_ms=40, use_ollama=False)
    maestro = MaestroAgent(metronome, acoustic, moise)
    musicians = {
        "violin_1": MusicianAgent("violin_1", "Concertmaster", sheet, acoustic, moise, hg, llm),
        "violin_2": MusicianAgent("violin_2", "SectionLeader", sheet, acoustic, moise, hg, llm),
        "piano": MusicianAgent("piano", "SectionLeader", sheet, acoustic, moise, hg, llm),
        "cello": MusicianAgent("cello", "Instrumentalist", sheet, acoustic, moise, hg, llm),
    }
    return metronome, sheet, acoustic, moise, hg, llm, maestro, musicians


# ---------- [ORG-02 & ORG-03 / 3-B] 2-measure gradual ramp + classical plateau ----------

def test_crescendo_and_diminuendo_gradual_ramp_and_plateau():
    moise = MoiseOrganization()
    moise.trigger_crescendo(current_measure=8)
    # Ramp across M8 (beats 0..3) and M9 (beats 0..3)
    b8_0 = moise.get_velocity_obligation_at_beat(8, 0.0)
    b8_3 = moise.get_velocity_obligation_at_beat(8, 3.0)
    b9_3 = moise.get_velocity_obligation_at_beat(9, 3.0)
    assert 0 < b8_0 < b8_3 < b9_3 == 16

    # After 2-bar ramp finishes, holds +16 forte plateau on M10 until Normal or Diminuendo (3-B)
    assert moise.get_velocity_obligation_at_beat(10, 0.0) == 16
    assert moise.dynamic_plateau == 16

    # Diminuendo smoothly ramps from +16 plateau down to -14 over 2 bars (M12-M13) and holds -14
    moise.trigger_diminuendo(current_measure=12)
    d12_0 = moise.get_velocity_obligation_at_beat(12, 0.0)
    d13_3 = moise.get_velocity_obligation_at_beat(13, 3.0)
    assert d12_0 > d13_3 == -14
    assert moise.get_velocity_obligation_at_beat(14, 0.0) == -14

    # Normal resets plateau back to 0
    moise.clear_directives()
    assert moise.get_velocity_obligation_at_beat(15, 0.0) == 0


# ---------- [ORG-04 / 4-A] Persistent Dramatic mood ----------

def test_persistent_dramatic_mood_until_normal():
    async def run():
        _, _, _, moise, _, _, maestro, _ = _build_stack()
        moise.trigger_dramatic()
        m1, _, _, _ = await maestro.deliberate(measure=3, deadline_ms=2500.0)
        m2, _, _, _ = await maestro.deliberate(measure=4, deadline_ms=2500.0)
        assert m1 == "dramatic" and m2 == "dramatic"
        moise.clear_directives()
        m3, _, _, _ = await maestro.deliberate(measure=5, deadline_ms=2500.0)
        assert m3 == "serene"

    asyncio.run(run())


# ---------- [MUS-02] & [MUS-03] Instrument pitch range & root preservation ----------

def test_piano_covering_cello_preserves_root_pitch_class():
    _, _, _, _, _, _, _, musicians = _build_stack()
    piano = musicians["piano"]
    # Measure 3 beat 2 has Cello D2 (MIDI 38) -> must never clamp to A1 (33)!
    _, extras = piano._build_compensation_notes(measure=3, compensating_targets=["cello"], chords=get_chords_for_measure(3))
    d2_notes = [n for n, target in extras if target == "cello" and n.beat == 2.0]
    assert len(d2_notes) == 2
    for n in d2_notes:
        assert n.midi % 12 == 2, f"Expected D pitch class (2), got MIDI {n.midi} (pc={n.midi % 12})"


def test_violin2_covering_cello_stays_within_physical_violin_range():
    _, _, _, _, _, _, _, musicians = _build_stack()
    v2 = musicians["violin_2"]
    for m in range(1, 5):
        _, extras = v2._build_compensation_notes(measure=m, compensating_targets=["cello"], chords=get_chords_for_measure(m))
        for n, _ in extras:
            assert 55 <= n.midi <= 91, f"Violin2 note MIDI {n.midi} out of physical G3..G6 range"


def test_fold_to_instrument_range_preserves_pitch_class():
    # D2 (38) folded into violin_2 (55..91) -> D4 (62)
    folded = fold_to_instrument_range("violin_2", 38)
    assert folded == 62
    assert folded % 12 == 38 % 12


# ---------- [MUS-06] Ornament anchor selection ----------

def test_ornament_anchor_selects_preceding_note_not_last_note():
    working = [
        (NoteSpec(beat=0.0, duration_beats=0.95, midi=79, velocity=85), False, None),  # G5
        (NoteSpec(beat=1.0, duration_beats=0.95, midi=83, velocity=87), False, None),  # B5
        (NoteSpec(beat=2.0, duration_beats=0.95, midi=86, velocity=88), False, None),  # D6
        (NoteSpec(beat=3.0, duration_beats=0.95, midi=81, velocity=84), False, None),  # A5
    ]
    anchor_15 = select_ornament_anchor(working, 1.5)
    assert anchor_15.beat == 1.0 and anchor_15.midi == 83
    anchor_35 = select_ornament_anchor(working, 3.5)
    assert anchor_35.beat == 3.0 and anchor_35.midi == 81


# ---------- [MUS-04] & [ORG-05] Stigmergic repair handoff (no 1-bar double melody) ----------

def test_repair_handoff_prevents_double_melody_overlap():
    async def run():
        _, _, acoustic, moise, _, _, maestro, musicians = _build_stack()
        # Simulate Measure 12 where violin_1 was faulted and published velocity=0
        musicians["violin_1"].set_faulted(True)
        acoustic.update_agent_level(12, "violin_1", 0)
        acoustic.update_agent_level(12, "violin_2", 70)
        acoustic.update_agent_level(12, "piano", 68)
        acoustic.update_agent_level(12, "cello", 74)

        # Measure 13: Maestro detects silence via AcousticSpaceArtifact -> Piano covers Violin1
        mood13, _, _, _ = await maestro.deliberate(measure=13, deadline_ms=2500.0)
        assert mood13 == "crisis_recovery"
        assert moise.compensation_map.get("violin_1") == "piano"
        acoustic.update_agent_level(13, "violin_1", 0)

        # Now Violin1 is repaired before Measure 14 -> publishes ready signal to AcousticSpaceArtifact
        musicians["violin_1"].set_faulted(False)
        mood14, _, _, _ = await maestro.deliberate(measure=14, deadline_ms=2500.0)
        assert mood14 != "crisis_recovery"
        assert moise.crisis_active is False
        assert moise.compensation_map == {}

    asyncio.run(run())


# ---------- [JCM-01] & [JCM-02] JaCaMoBridge race barrier & boot_id reset ----------

def test_jacamo_bridge_context_barrier_and_boot_id_reset():
    async def run():
        bridge = JaCaMoBridge()
        seq = bridge.open_tick(
            measure=1, bpm=72.0, base_bpm=72.0, deadline_ms=2800.0,
            harmonic_context="D Major (I) -> A Major (V)", is_cadenza=False,
            forced_directive=None, faulted_agents=[], ready_agents=[],
        )

        # Simulate fast musician calling wait_measure_context BEFORE set_measure_context runs
        async def delayed_set():
            await asyncio.sleep(0.03)
            bridge.set_measure_context(seq, {"measure": 1, "bpm": 72.0})

        waiter = asyncio.create_task(bridge.wait_measure_context(seq, timeout_sec=0.5))
        setter = asyncio.create_task(delayed_set())
        ctx = await waiter
        await setter
        assert ctx is not None and ctx["measure"] == 1

        # Simulate stale JVM polling with last_seq=99 and old boot_id after FastAPI restart
        tick = await bridge.wait_for_tick(last_seq=99, client_boot_id="stale_old_boot", timeout_sec=0.2)
        assert tick["seq"] == 1
        assert tick["boot_id"] == bridge.boot_id

    asyncio.run(run())


# ---------- [JCM-04] Zero-LLM instant safe fallback ----------

def test_safe_fallback_measure_is_instant_and_skips_llm():
    _, _, _, _, _, llm, _, musicians = _build_stack()
    llm.configure(simulated_latency_ms=3500)  # would stall if LLM were called!
    t0 = time.perf_counter()
    evs, dec, tim, _, avg_vel = musicians["violin_1"].build_safe_fallback_measure(
        measure=1,
        bpm=72.0,
        measure_start_offset_ms=0.0,
        chords=get_chords_for_measure(1),
        harmonic_context="D Major (I) -> A Major (V)",
        conductor_directive="Normal",
        deadline_ms=2500.0,
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert elapsed_ms < 50.0
    assert len(evs) > 0
    assert avg_vel > 0
    assert tim.status == "FALLBACK_DEADLINE"
    assert tim.llm_ms == 0.0
    assert "0 ms LLM" in dec.decision.reasoning


# ---------- [LLM-02] & [LLM-05] Seed reproducibility & instant Ollama error fallback ----------

def test_llm_seed_reproducibility_and_no_double_sleep_on_ollama_error():
    async def run():
        # Real Ollama LLM mode must be enabled by default for academic deployments
        assert LLMInterpreter().use_ollama is True

        llm_a = LLMInterpreter(random_seed=123)
        llm_b = LLMInterpreter(random_seed=123)
        llm_a.configure(simulated_latency_ms=40, use_ollama=False)
        llm_b.configure(simulated_latency_ms=40, use_ollama=False)
        d1, s1 = await llm_a.interpret(
            "violin_1", "Concertmaster", 3, "G Major -> D Major", "serene", "Normal",
            {"piano": 66, "violin_1": 76}, 0, False, [],
        )
        d2, s2 = await llm_b.interpret(
            "violin_1", "Concertmaster", 3, "G Major -> D Major", "serene", "Normal",
            {"piano": 66, "violin_1": 76}, 0, False, [],
        )
        assert s1 == s2 == "constrained_ai"
        assert d1 == d2

        # Ollama unreachable should fall back IMMEDIATELY without sleeping simulated_latency_ms (3500ms)
        llm_fail = LLMInterpreter(ollama_url="http://127.0.0.1:1/unreachable", random_seed=7)
        llm_fail.configure(simulated_latency_ms=3500, use_ollama=True)
        t0 = time.perf_counter()
        _, src = await llm_fail.interpret(
            "cello", "Instrumentalist", 1, "D Major -> A Major", "serene", "Normal",
            {"piano": 66}, 16, False, [], timeout_sec=0.35,
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        await llm_fail.aclose()
        assert src == "ollama_fallback"
        assert elapsed_ms < 2500.0  # definitely did NOT sleep 3500ms (Windows TCP RST takes ~1-2s)

    asyncio.run(run())


# ---------- [LLM-04] HarmonyGuardian m2 clash, out-of-key, and strong-beat ornament ----------

def test_harmony_guardian_validates_m2_out_of_key_and_strong_beat_ornament():
    hg = HarmonyGuardian()
    chords = get_chords_for_measure(1)  # Beat 0: D Major [D=2, F#=6, A=9]

    # G5 (79, pc=7) is a minor 2nd above F#5 (78, pc=6) -> snapped to F#5 (78)
    fixed, log = hg.validate_note(1, "violin_1", 0.5, 79, chords, is_ornament=True)
    assert fixed == 78 and log is not None and "minor-second" in log.reason

    # F5 (77, pc=5) is outside D Major scale -> snapped to F#5 (78)
    fixed2, log2 = hg.validate_note(1, "violin_1", 1.5, 77, chords, is_ornament=True)
    assert fixed2 == 78 and log2 is not None and "outside D Major" in log2.reason

    # E5 (76, pc=4) is in D Major and 2 semitones from D/F# (no m2), allowed on off-beat, snapped on strong beat ornament!
    ok_offbeat, log_off = hg.validate_note(1, "violin_1", 1.5, 76, chords, is_ornament=True)
    assert ok_offbeat == 76 and log_off is None

    snapped_strong, log_strong = hg.validate_note(1, "violin_1", 0.0, 76, chords, is_ornament=True)
    assert snapped_strong in (74, 78) and log_strong is not None and "strong beat" in log_strong.reason


# ---------- [QUAL-01] Pydantic v2 strict bounds ----------

def test_pydantic_models_enforce_bounds():
    with pytest.raises(ValidationError):
        ScheduledMidiEvent(
            event_id="x", timestamp_ms=0, end_timestamp_ms=100, measure=1, beat=0.0,
            duration_ms=100, channel=0, agent="piano", midi=150, note_name="C9", velocity=80,
        )
    with pytest.raises(ValidationError):
        AgentDecisionDetail(velocity_adjustment="+0", articulation="legato", octave_shift=3, reasoning="bad")
    with pytest.raises(ValidationError):
        JaCaMoMaestroDecisionRequest(seq=0, measure=1)  # seq must be >= 1


# ---------- [SYNC-03] Hybrid SessionHub isolation ----------

def test_session_hub_isolates_python_sessions_and_shares_jacamo_room():
    hub = SessionHub()
    s1 = hub.get_or_create_session("tab-aaa")
    s2 = hub.get_or_create_session("tab-bbb")
    assert s1.session_id != s2.session_id
    assert s1.scheduler is not s2.scheduler

    # When JaCaMo JVM connects, both tabs map to the shared jacamo_main room
    hub.jacamo_bridge.record_heartbeat("JaCaMo 1.3.1 JVM")
    j1 = hub.get_or_create_session("tab-ccc")
    j2 = hub.get_or_create_session("tab-ddd")
    assert j1 is j2 is hub.jacamo_session


# ---------- [LLM-03 / 6-A] Honest FastTheory ChordSnap without fake music21 ----------

def test_harmony_guardian_is_pure_fasttheory():
    hg = HarmonyGuardian()
    assert hg.engine_name == "FastTheory ChordSnap"


# ---------- [SYNC-01 / 7-B] No ceremonial heapq priority_queue ----------

def test_scheduler_uses_measure_batching_without_ceremonial_heapq():
    async def noop(_):
        pass

    sched = LookAheadSyncScheduler(broadcast=noop, allow_jacamo=False)
    assert not hasattr(sched, "priority_queue")
    status = sched.get_status()
    assert "buffered_events_count" in status
    assert "priority_queue_size" not in status


# ---------- [SYNC-06 / 9-A] Ensemble Quorum = 2 & 10/10 single/double coverage ----------

def test_quorum_two_and_full_single_double_fault_coverage():
    moise = MoiseOrganization()
    insts = ["violin_1", "violin_2", "piano", "cello"]

    # All 4 single-fault and all 6 double-fault combinations (10/10) must be 100% covered
    for k in (1, 2):
        for combo in itertools.combinations(insts, k):
            plan = moise.resolve_compensation_plan(set(combo))
            assert set(plan.keys()) == set(combo), f"Uncovered combo {combo}: {plan}"
            assert set(plan.values()).isdisjoint(set(combo))

    # 3+ faults breach Quorum (<2 healthy) -> empty compensation map (Maestro HOLD)
    for combo in itertools.combinations(insts, 3):
        assert moise.resolve_compensation_plan(set(combo)) == {}
    assert moise.resolve_compensation_plan(set(insts)) == {}


def test_scheduler_quorum_hold_freezes_and_resumes_on_repair():
    async def run():
        events = []

        async def capture(msg):
            events.append(msg)

        sched = LookAheadSyncScheduler(broadcast=capture, allow_jacamo=False)
        sched.running = True
        for inst in ("violin_1", "violin_2", "cello"):
            await sched.inject_agent_fault(inst, True)
        assert sched.healthy_instrument_count() == 1

        async def repair_soon():
            await asyncio.sleep(0.08)
            await sched.inject_agent_fault("violin_1", False)

        repair_task = asyncio.create_task(repair_soon())
        held = await sched._wait_for_ensemble_quorum(upcoming_measure=5, wait_current_end_wall=None)
        await repair_task

        assert held is True
        assert sched.quorum_hold is False
        assert sched.healthy_instrument_count() == 2
        hold_msgs = [e for e in events if e.get("type") == "quorum_hold"]
        assert len(hold_msgs) == 2
        assert hold_msgs[0]["active"] is True and hold_msgs[1]["active"] is False

    asyncio.run(run())


# ---------- [MUS-08 / 5-B] Offline FluidR3_GM acoustic samples bundled ----------

def test_offline_acoustic_samples_bundled():
    root = Path("prototype/frontend/samples")
    assert len(list((root / "piano").glob("*.mp3"))) == 12
    assert len(list((root / "violin").glob("*.mp3"))) == 8
    assert len(list((root / "cello").glob("*.mp3"))) == 8


# ---------- Auto-cycle dynamics (M8 crescendo -> M13-14 dramatic -> M15-16 cadenza -> M17 reset) ----------

def test_auto_cycle_dynamics_dramatic_wakes_and_resets_at_m17():
    async def run():
        async def noop(_):
            pass

        sched = LookAheadSyncScheduler(broadcast=noop, allow_jacamo=False)
        sched.llm.configure(simulated_latency_ms=10, use_ollama=False)
        moods = {}
        for m in range(1, 19):
            mood, _, _, _ = await sched.maestro.deliberate(measure=m, deadline_ms=2500.0)
            moods[m] = mood
        assert moods[7] == "serene"
        assert moods[8] == "crescendo"
        assert moods[9] == "crescendo"
        assert moods[10] == "forte_plateau"
        assert moods[13] == "dramatic"
        assert moods[14] == "dramatic"
        assert moods[15] == "cadenza"
        assert moods[16] == "cadenza"
        # New 16-measure Canon cycle (M17 = Cycle 1) resets auto plateau cleanly back to serene!
        assert moods[17] == "serene"
        assert sched.moise.dynamic_plateau == 0

        # Manual user crescendo plateau MUST persist across M17 until Normal/Diminuendo
        sched.moise.trigger_crescendo(15, auto=False)
        sched.moise._sync_completed_ramps(17)
        assert sched.moise.maybe_reset_auto_plateau(17) is False
        assert sched.moise.dynamic_plateau == 16

    asyncio.run(run())


# ---------- Option B: Pre-emptive Re-Buffer replaces Measure N+1 in-place with immediate compensation ----------

def test_option_b_preemptive_rebuffer_replaces_measure_in_place():
    async def run():
        async def noop(_):
            pass

        sched = LookAheadSyncScheduler(broadcast=noop, allow_jacamo=False)
        sched.llm.configure(simulated_latency_ms=20, use_ollama=False)
        b1 = await sched._compute_next_measure(available_window_ms=3000.0)
        assert b1.measure == 1 and b1.rebuffered is False
        sched._playing_measure = 1

        # Speculatively buffer healthy Measure 2
        b2 = await sched._compute_next_measure(available_window_ms=3000.0)
        assert b2.measure == 2 and b2.rebuffered is False
        assert b2.crisis_active is False
        orig_start_ms = b2.measure_start_offset_ms

        # Mid-measure fault on Violin 1 -> Option B pre-emptive re-buffer of Measure 2 in-place!
        await sched.inject_agent_fault("violin_1", True)
        b2_rebuf = await sched._compute_next_measure(
            available_window_ms=2000.0,
            replace_measure=(b2.measure, orig_start_ms),
        )
        assert b2_rebuf.measure == 2
        assert b2_rebuf.rebuffered is True
        assert b2_rebuf.measure_start_offset_ms == orig_start_ms
        assert b2_rebuf.crisis_active is True
        assert b2_rebuf.compensation_map.get("violin_1") == "piano"
        assert b2_rebuf.bpm < b2.bpm  # -4% crisis tempo adjustment
        assert sched.metronome.current_measure == 2

    asyncio.run(run())


# ---------- MaestroAgent Illness / Hold & Recovery ----------

def test_maestro_illness_pauses_measures_and_resumes_on_recovery():
    async def run():
        events = []

        async def capture(msg):
            events.append(msg)

        sched = LookAheadSyncScheduler(broadcast=capture, allow_jacamo=False)
        sched.MAESTRO_HALT_STAGGER_SEC = 0.01  # fast deterministic stagger for unit test
        sched.running = True
        sched._playing_measure = 4
        sched._server_t0 = time.monotonic() - 10.0

        # Maestro falls ill -> agents independently perceive & halt -> THEN measures freeze!
        await sched.inject_maestro_fault(True)
        assert sched.maestro_faulted is True
        assert sched.moise.maestro_faulted is True
        assert sched.paused is True

        types_order = [e.get("type") for e in events]
        assert "maestro_unwell_started" in types_order
        halt_events = [e for e in events if e.get("type") == "agent_maestro_halt"]
        assert {e["agent"] for e in halt_events} == {"violin_1", "violin_2", "piano", "cello"}
        # Measures must freeze AFTER all 4 musician agents emit agent_maestro_halt
        last_halt_idx = max(i for i, e in enumerate(events) if e.get("type") == "agent_maestro_halt")
        hold_idx = next(i for i, e in enumerate(events) if e.get("type") == "maestro_hold" and e.get("active"))
        assert hold_idx > last_halt_idx

        norms = sched.moise.evaluate_norms(4, False)
        assert any(n.norm_id == "n_maestro_hold" for n in norms)

        # Generic resume must NOT unpause while Maestro is still unwell
        await sched.resume()
        assert sched.paused is True

        # Recover Maestro -> clears agent halts & resumes orchestra automatically
        await sched.inject_maestro_fault(False)
        assert sched.maestro_faulted is False
        assert sched.paused is False
        assert len(sched._maestro_halted_agents) == 0
        hold_msgs = [e for e in events if e.get("type") == "maestro_hold"]
        assert len(hold_msgs) == 2
        assert hold_msgs[0]["active"] is True and hold_msgs[1]["active"] is False
        assert any(e.get("type") == "session_resumed" for e in events)

    asyncio.run(run())


# ---------- [A1-c] LLMOutputValidator two-stage sanitize/reject tests ----------

def test_llm_output_validator_sanitizes_single_violation_and_blocks_ornament():
    # Invalid articulation -> "legato", source="ollama_sanitized"
    r_art = validate_and_sanitize_decision(
        {
            "velocity_adjustment": "+6",
            "articulation": "wild_shredding",
            "octave_shift": 0,
            "ornamentation": "none",
            "reasoning": "Warm baroque phrase.",
        },
        velocity_obligation=0,
        can_ornament=False,
    )
    assert r_art.source == "ollama_sanitized"
    assert r_art.violations == ["articulation"]
    assert r_art.decision is not None
    assert r_art.decision.articulation == "legato"
    assert "[Sanitized: articulation]" in r_art.decision.reasoning

    # can_ornament=False with valid ornament -> blocked to "none", source="ollama_sanitized"
    r_orn = validate_and_sanitize_decision(
        {
            "velocity_adjustment": "+4",
            "articulation": "legato_vibrato",
            "octave_shift": 0,
            "ornamentation": "baroque_trill_beat_2",
            "reasoning": "Trying trill without permission.",
        },
        velocity_obligation=0,
        can_ornament=False,
    )
    assert r_orn.source == "ollama_sanitized"
    assert r_orn.violations == ["ornamentation"]
    assert r_orn.decision is not None
    assert r_orn.decision.ornamentation == "none"

    # Invalid velocity_adjustment -> falls back to velocity_obligation
    r_vel = LLMOutputValidator.validate_and_sanitize_decision(
        {
            "velocity_adjustment": "+999",
            "articulation": "staccato",
            "octave_shift": 0,
            "ornamentation": "none",
            "reasoning": "",
        },
        velocity_obligation=12,
        can_ornament=False,
    )
    assert r_vel.source == "ollama_sanitized"
    assert r_vel.violations == ["velocity_adjustment"]
    assert r_vel.decision is not None
    assert r_vel.decision.velocity_adjustment == "+12"
    assert r_vel.decision.reasoning.startswith("Ollama LLM interpretation applied.")

    # Out-of-range octave_shift -> clamped to 1, reasoning truncated <= 220
    long_reason = "x" * 300
    r_oct = validate_and_sanitize_decision(
        {
            "velocity_adjustment": "-5",
            "articulation": "marcato",
            "octave_shift": 4,
            "ornamentation": "none",
            "reasoning": long_reason,
        },
        velocity_obligation=0,
        can_ornament=False,
    )
    assert r_oct.source == "ollama_sanitized"
    assert r_oct.violations == ["octave_shift"]
    assert r_oct.decision is not None
    assert r_oct.decision.octave_shift == 1
    assert len(r_oct.decision.reasoning) <= 220

    # Valid payload with allowed ornament when can_ornament=True -> source="ollama"
    r_ok = validate_and_sanitize_decision(
        {
            "velocity_adjustment": "+8",
            "articulation": "cantabile_expressive",
            "octave_shift": 0,
            "ornamentation": "passing_tone_on_beat_4",
            "reasoning": "Expressive cadenza.",
        },
        velocity_obligation=0,
        can_ornament=True,
    )
    assert r_ok.source == "ollama"
    assert r_ok.violations == []
    assert r_ok.decision is not None
    assert r_ok.decision.ornamentation == "passing_tone_on_beat_4"


def test_llm_output_validator_rejects_two_or_more_violations_and_non_dict():
    r_multi = validate_and_sanitize_decision(
        {
            "velocity_adjustment": "LOUD",
            "articulation": "metal_tremolo",
            "octave_shift": 0,
            "ornamentation": "none",
            "reasoning": "Bad multi-field output.",
        },
        velocity_obligation=0,
        can_ornament=False,
    )
    assert r_multi.source == "ollama_rejected"
    assert r_multi.decision is None
    assert "articulation" in r_multi.violations and "velocity_adjustment" in r_multi.violations

    r_list = validate_and_sanitize_decision(["not", "a", "dict"])
    assert r_list.source == "ollama_rejected"
    assert r_list.decision is None
    assert r_list.violations == ["payload_not_dict"]

    async def run():
        llm = LLMInterpreter(random_seed=7)
        llm.configure(simulated_latency_ms=3000, use_ollama=True)

        async def fake_query(**_kwargs):
            return LLMValidationResult(
                decision=None,
                source="ollama_rejected",
                violations=["articulation", "velocity_adjustment"],
            )

        llm._query_ollama = fake_query  # type: ignore[method-assign]
        t0 = time.perf_counter()
        decision, source = await llm.interpret(
            "violin_1", "Concertmaster", 2, "D Major -> A Major", "serene", "Normal",
            {"piano": 66, "violin_1": 76}, 0, False, [],
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert source == "ollama_rejected"
        assert "LLMOutputValidator rejected:" in decision.reasoning
        assert elapsed_ms < 500.0  # must NOT sleep simulated_latency_ms

    asyncio.run(run())


# ---------- [B1] WebSocket malformed JSON / invalid BPM guard ----------

def test_websocket_malformed_json_and_invalid_bpm_do_not_disconnect():
    from fastapi.testclient import TestClient

    client = TestClient(app)
    with client.websocket_connect("/ws/orchestra?session_id=test-b1") as ws:
        initial = ws.receive_json()
        assert initial["type"] == "state_snapshot"

        # Malformed JSON must return rejected control_ack and keep socket alive
        ws.send_text("{this is not valid json")
        ack1 = ws.receive_json()
        assert ack1 == {
            "type": "control_ack",
            "action": "",
            "rejected": True,
            "message": "Invalid command payload",
        }

        # Invalid BPM type must return rejected control_ack and keep socket alive
        ws.send_json({"action": "set_bpm", "bpm": "not-a-number"})
        ack2 = ws.receive_json()
        assert ack2["type"] == "control_ack"
        assert ack2["action"] == "set_bpm"
        assert ack2["rejected"] is True
        assert ack2["message"] == "Invalid command payload"

        # Non-object JSON must also be rejected cleanly
        ws.send_text("[1, 2, 3]")
        ack3 = ws.receive_json()
        assert ack3["type"] == "control_ack"
        assert ack3["rejected"] is True

        # Same connection must still respond to clock_ping
        ws.send_json({"action": "clock_ping", "client_ts": 42})
        pong = ws.receive_json()
        assert pong["type"] == "clock_pong"
        assert pong["client_ts"] == 42


# ---------- [B2-a] Scheduler auto-recovery & clean stop on 3 consecutive errors ----------

def test_scheduler_recovers_single_error_and_stops_cleanly_after_three_consecutive():
    async def run():
        # Part 1: Single transient error on M2 -> emits warn, serves fallback, recovers on M3
        events_1 = []

        async def capture_1(msg):
            events_1.append(msg)

        sched_1 = LookAheadSyncScheduler(broadcast=capture_1, allow_jacamo=False)
        sched_1.PRE_ROLL_LEAD_SEC = 0.01
        sched_1.llm.configure(simulated_latency_ms=5, use_ollama=False)
        orig_compute_1 = sched_1._compute_next_measure
        calls_1 = {"n": 0}

        async def flaky_compute(available_window_ms: float, replace_measure=None):
            calls_1["n"] += 1
            if calls_1["n"] == 2:
                raise RuntimeError("transient glitch on M2")
            bundle = await orig_compute_1(available_window_ms=available_window_ms, replace_measure=replace_measure)
            bundle.measure_duration_ms = 60.0
            bundle.measure_start_offset_ms = (bundle.measure - 1) * 60.0
            sched_1._buffered_bundles[bundle.measure] = bundle
            if calls_1["n"] >= 3:
                sched_1.running = False
            return bundle

        sched_1._compute_next_measure = flaky_compute  # type: ignore[method-assign]
        sched_1.running = True
        await sched_1._run_loop()

        warn_events = [e for e in events_1 if e.get("type") == "system_event" and e.get("level") == "warn"]
        assert len(warn_events) == 1
        assert "transient glitch on M2" in warn_events[0]["detail"]
        assert not any(e.get("type") == "session_stopped" for e in events_1)

        # Part 2: 3 consecutive errors -> stops cleanly and emits session_stopped
        events_2 = []

        async def capture_2(msg):
            events_2.append(msg)

        sched_2 = LookAheadSyncScheduler(broadcast=capture_2, allow_jacamo=False)
        sched_2.PRE_ROLL_LEAD_SEC = 0.01
        sched_2.llm.configure(simulated_latency_ms=5, use_ollama=False)
        orig_compute_2 = sched_2._compute_next_measure
        calls_2 = {"n": 0}

        async def broken_after_m1(available_window_ms: float, replace_measure=None):
            calls_2["n"] += 1
            if calls_2["n"] == 1:
                bundle = await orig_compute_2(available_window_ms=available_window_ms, replace_measure=replace_measure)
                bundle.measure_duration_ms = 20.0
                bundle.measure_start_offset_ms = 0.0
                sched_2._buffered_bundles[1] = bundle
                return bundle
            raise RuntimeError(f"persistent failure #{calls_2['n']}")

        sched_2._compute_next_measure = broken_after_m1  # type: ignore[method-assign]
        sched_2.running = True
        await sched_2._run_loop()

        assert sched_2.running is False
        danger_events = [e for e in events_2 if e.get("type") == "system_event" and e.get("level") == "danger"]
        assert len(danger_events) == 1
        assert "3 consecutive" in danger_events[0]["detail"]
        assert any(e.get("type") == "session_stopped" for e in events_2)

        # Part 3: Missing key in _buffered_bundles does not raise KeyError
        events_3 = []

        async def capture_3(msg):
            events_3.append(msg)
            if msg.get("type") == "session_started":
                # Simulate unexpected missing Measure 1 entry before loop reads it
                sched_3._buffered_bundles.pop(1, None)

        sched_3 = LookAheadSyncScheduler(broadcast=capture_3, allow_jacamo=False)
        sched_3.PRE_ROLL_LEAD_SEC = 0.01
        sched_3.llm.configure(simulated_latency_ms=5, use_ollama=False)
        orig_compute_3 = sched_3._compute_next_measure

        async def stop_on_m2(available_window_ms: float, replace_measure=None):
            bundle = await orig_compute_3(available_window_ms=available_window_ms, replace_measure=replace_measure)
            bundle.measure_duration_ms = 20.0
            bundle.measure_start_offset_ms = (bundle.measure - 1) * 20.0
            sched_3._buffered_bundles[bundle.measure] = bundle
            if bundle.measure >= 2:
                sched_3.running = False
            return bundle

        sched_3._compute_next_measure = stop_on_m2  # type: ignore[method-assign]
        sched_3.running = True
        await sched_3._run_loop()

        missing_warns = [
            e for e in events_3
            if e.get("type") == "system_event" and "missing from buffer" in e.get("detail", "").lower()
        ]
        assert len(missing_warns) == 1
        assert not any(e.get("type") == "session_stopped" for e in events_3)

    asyncio.run(run())


# ---------- [B3] Safe octave_shift clamping in process_jacamo_musician_decision ----------

def test_process_jacamo_musician_decision_clamps_out_of_range_octave_shift():
    async def run():
        async def noop(_):
            pass

        bridge = JaCaMoBridge()
        sched = LookAheadSyncScheduler(broadcast=noop, jacamo_bridge=bridge, allow_jacamo=True)
        chords = get_chords_for_measure(1)

        for idx, (raw_oct, expected_oct) in enumerate([(5, 1), (-4, -1), ("bad", 0)], start=1):
            seq = bridge.open_tick(
                measure=idx,
                bpm=72.0,
                base_bpm=72.0,
                deadline_ms=2500.0,
                harmonic_context="D Major (I) -> A Major (V)",
                is_cadenza=False,
                forced_directive=None,
                faulted_agents=[],
                ready_agents=[],
            )
            bridge.set_measure_context(
                seq,
                {
                    "measure": idx,
                    "bpm": 72.0,
                    "start_offset_ms": 0.0,
                    "chords": chords,
                    "harmonic_context": "D Major (I) -> A Major (V)",
                    "conductor_directive": "Normal",
                    "is_cadenza": False,
                    "remaining_deadline_ms": 2000.0,
                },
            )
            resp = await sched.process_jacamo_musician_decision(
                {
                    "seq": seq,
                    "agent": "violin_1",
                    "measure": idx,
                    "velocity_adjustment": "+0",
                    "articulation": "legato",
                    "octave_shift": raw_oct,
                    "ornamentation": "none",
                    "reasoning": f"Test raw_oct={raw_oct}",
                    "source": "jacamo_bdi",
                    "llm_ms": 5.0,
                    "total_ms": 10.0,
                    "faulted": False,
                }
            )
            assert resp["ok"] is True
            stored = bridge._musician_results[seq]["violin_1"]
            assert stored["decision"].decision.octave_shift == expected_oct

    asyncio.run(run())



