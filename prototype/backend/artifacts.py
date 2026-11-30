from __future__ import annotations

from typing import Dict, List, Optional
from .models import ChordSpec, NoteSpec
from .score_canon_d import (
    get_base_notes,
    get_chords_for_measure,
    get_harmonic_context_str,
    is_cadenza_measure,
)


class MetronomeArtifact:
    """
    CArtAgO MetronomeArtifact equivalent.
    Orchestra master clock: manages BPM, measure index, and cumulative absolute measure timestamps.
    """

    def __init__(self, initial_bpm: float = 72.0) -> None:
        self.base_bpm: float = initial_bpm
        self.current_bpm: float = initial_bpm
        self.current_measure: int = 0
        self.cumulative_offset_ms: float = 0.0
        self.measure_start_offsets: Dict[int, float] = {}
        self.measure_durations: Dict[int, float] = {}
        self.beats_per_measure: int = 4

    def reset(self, bpm: Optional[float] = None) -> None:
        if bpm is not None:
            self.base_bpm = bpm
            self.current_bpm = bpm
        else:
            self.current_bpm = self.base_bpm
        self.current_measure = 0
        self.cumulative_offset_ms = 0.0
        self.measure_start_offsets.clear()
        self.measure_durations.clear()

    def set_bpm(self, new_bpm: float, update_base: bool = True) -> float:
        clamped = round(max(44.0, min(140.0, float(new_bpm))), 1)
        self.current_bpm = clamped
        if update_base:
            self.base_bpm = clamped
        return self.current_bpm

    def measure_duration_ms(self, bpm: Optional[float] = None) -> float:
        use_bpm = bpm if bpm is not None else self.current_bpm
        return (60.0 / use_bpm) * self.beats_per_measure * 1000.0

    def allocate_next_measure(self) -> tuple[int, float, float, float]:
        self.current_measure += 1
        m = self.current_measure
        start_ms = self.cumulative_offset_ms
        dur_ms = self.measure_duration_ms(self.current_bpm)
        self.measure_start_offsets[m] = start_ms
        self.measure_durations[m] = dur_ms
        self.cumulative_offset_ms = start_ms + dur_ms
        return m, self.current_bpm, start_ms, dur_ms


class SheetMusicArtifact:
    """
    CArtAgO SheetMusicArtifact equivalent.
    Provides measure-indexed note skeletons and harmonic chord progressions for Pachelbel's Canon in D.
    """

    def __init__(self, piece_name: str = "Pachelbel - Canon in D") -> None:
        self.piece_name = piece_name

    def get_part(self, agent: str, measure: int, simplified_piano: bool = False) -> List[NoteSpec]:
        return get_base_notes(agent, measure, simplified_piano=simplified_piano)

    def get_chords(self, measure: int) -> List[ChordSpec]:
        return get_chords_for_measure(measure)

    def get_harmonic_context(self, measure: int) -> str:
        return get_harmonic_context_str(measure)

    def is_cadenza(self, measure: int) -> bool:
        return is_cadenza_measure(measure)


class AcousticSpaceArtifact:
    """
    CArtAgO AcousticSpaceArtifact equivalent.
    Shared concert hall acoustic memory where each agent publishes its average velocity per measure
    and observes peers' loudness or silence.
    """

    def __init__(self) -> None:
        self.history: Dict[int, Dict[str, int]] = {}
        self.conductor_mood: str = "serene"
        self.conductor_directive: str = "Maintain a warm, balanced baroque opening."
        self.latest_summary: Dict[str, int] = {
            "violin_1": 76,
            "violin_2": 68,
            "piano": 66,
            "cello": 74,
        }

    def reset(self) -> None:
        self.history.clear()
        self.conductor_mood = "serene"
        self.conductor_directive = "Maintain a warm, balanced baroque opening."
        self.latest_summary = {
            "violin_1": 76,
            "violin_2": 68,
            "piano": 66,
            "cello": 74,
        }

    def update_agent_level(self, measure: int, agent: str, avg_velocity: int) -> None:
        if measure not in self.history:
            self.history[measure] = {}
        self.history[measure][agent] = avg_velocity
        self.latest_summary[agent] = avg_velocity

    def get_summary(self, measure: int) -> Dict[str, int]:
        if measure in self.history:
            merged = dict(self.latest_summary)
            merged.update(self.history[measure])
            return merged
        return dict(self.latest_summary)

    def set_directive(self, mood: str, directive_text: str) -> None:
        self.conductor_mood = mood
        self.conductor_directive = directive_text
