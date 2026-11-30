from __future__ import annotations

from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class NoteSpec(BaseModel):
    beat: float = Field(..., description="0-indexed beat position within measure (0.0 to <4.0)")
    duration_beats: float = Field(..., description="Duration in quarter-note beats")
    midi: int = Field(..., ge=21, le=108)
    velocity: int = Field(default=76, ge=1, le=127)


class ChordSpec(BaseModel):
    beat: float
    name: str
    roman: str
    pitch_classes: List[int]  # 0..11 (C=0, C#=1, D=2, ...)


class ScheduledMidiEvent(BaseModel):
    event_id: str
    timestamp_ms: float
    end_timestamp_ms: float
    measure: int
    beat: float
    duration_ms: float
    channel: int
    agent: str
    midi: int
    note_name: str
    velocity: int
    articulation: str = "legato"
    is_ornament: bool = False
    harmony_corrected: bool = False
    original_midi: Optional[int] = None
    compensated: bool = False
    compensated_for: Optional[str] = None


class HarmonyCorrectionLog(BaseModel):
    measure: int
    agent: str
    beat: float
    chord_name: str
    original_midi: int
    original_note: str
    corrected_midi: int
    corrected_note: str
    reason: str


class AgentDecisionDetail(BaseModel):
    velocity_adjustment: str
    articulation: str
    octave_shift: int = 0
    ornamentation: str = "none"
    reasoning: str


class AgentDecisionPayload(BaseModel):
    agent: str
    role: str
    measure: int
    harmonic_context: str
    conductor_directive: str
    acoustic_feedback: Dict[str, int]
    decision: AgentDecisionDetail


class AgentTimingMetrics(BaseModel):
    agent: str
    role: str
    status: str  # BUFFERED | FALLBACK_DEADLINE | FAULT_SILENT | COMPENSATING
    perceive_ms: float
    llm_ms: float
    harmony_ms: float
    total_ms: float
    deadline_ms: float
    headroom_ms: float
    source: str  # ollama | constrained_ai | deadline_fallback | fault


class ActiveNormState(BaseModel):
    norm_id: str
    norm_type: str  # obligation | permission
    role: str
    target_agents: List[str]
    description: str
    remaining_measures: Optional[int] = None
    active: bool = True


class MeasureBundle(BaseModel):
    type: str = "measure_bundle"
    engine_mode: str = "python_mas"  # jacamo_jvm | python_mas
    measure: int
    cycle_measure: int
    bpm: float
    base_bpm: float
    measure_start_offset_ms: float
    measure_duration_ms: float
    computed_at_server_ms: float
    lookahead_lead_ms: float
    harmonic_context: str
    chords: List[ChordSpec]
    conductor_mood: str
    conductor_directive: str
    is_cadenza: bool
    crisis_active: bool
    faulted_agents: List[str]
    compensation_map: Dict[str, str] = Field(default_factory=dict)  # missing_agent -> helper_agent
    events: List[ScheduledMidiEvent]
    priority_queue_size: int
    agent_timings: List[AgentTimingMetrics]
    decisions: List[AgentDecisionPayload]
    norms_active: List[ActiveNormState]
    acoustic_summary: Dict[str, int]
    harmony_logs: List[HarmonyCorrectionLog]
