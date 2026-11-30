from __future__ import annotations

from typing import List, Optional, Tuple
from .models import ChordSpec, HarmonyCorrectionLog
from .score_canon_d import midi_to_name

try:
    import music21  # type: ignore
    HAS_MUSIC21 = True
except Exception:
    HAS_MUSIC21 = False

D_MAJOR_SCALE_PCS = {2, 4, 6, 7, 9, 11, 1}


class HarmonyGuardian:
    """
    HarmonyGuardian Validation Layer.
    Checks LLM-proposed ornamentations and notes against the measure's active chord.
    Snaps harsh dissonances (minor 2nd clash or out-of-key tones) to the nearest chord tone.
    """

    def __init__(self) -> None:
        self.engine_name = "music21 + ChordSnap" if HAS_MUSIC21 else "FastTheory ChordSnap"

    @staticmethod
    def _active_chord(beat: float, chords: List[ChordSpec]) -> ChordSpec:
        active = chords[0]
        for chord in chords:
            if beat >= chord.beat:
                active = chord
        return active

    @staticmethod
    def _nearest_chord_tone(midi: int, chord_pcs: List[int]) -> int:
        best_midi = midi
        best_dist = 999
        for candidate in range(max(24, midi - 6), min(104, midi + 7)):
            if (candidate % 12) in chord_pcs:
                dist = abs(candidate - midi)
                if dist < best_dist:
                    best_dist = dist
                    best_midi = candidate
        return best_midi

    def validate_note(
        self,
        measure: int,
        agent: str,
        beat: float,
        midi: int,
        chords: List[ChordSpec],
        is_ornament: bool = False,
    ) -> Tuple[int, Optional[HarmonyCorrectionLog]]:
        chord = self._active_chord(beat, chords)
        pc = midi % 12

        if pc in chord.pitch_classes:
            return midi, None

        harsh_clash = any(
            min((pc - c_pc) % 12, (c_pc - pc) % 12) == 1
            for c_pc in chord.pitch_classes
        )
        out_of_key = pc not in D_MAJOR_SCALE_PCS
        strong_beat = abs(beat - round(beat)) < 0.05 and int(round(beat)) in (0, 2)

        if out_of_key or harsh_clash or (strong_beat and is_ornament):
            corrected = self._nearest_chord_tone(midi, chord.pitch_classes)
            reason_parts = []
            if out_of_key:
                reason_parts.append("outside D Major scale")
            if harsh_clash:
                reason_parts.append(f"minor-second (m2) dissonance against {chord.name}")
            if not reason_parts:
                reason_parts.append("non-chord ornament on strong beat")

            log = HarmonyCorrectionLog(
                measure=measure,
                agent=agent,
                beat=beat,
                chord_name=f"{chord.name} ({chord.roman})",
                original_midi=midi,
                original_note=midi_to_name(midi),
                corrected_midi=corrected,
                corrected_note=midi_to_name(corrected),
                reason=f"{', '.join(reason_parts)} → snapped to nearest chord tone {midi_to_name(corrected)}.",
            )
            return corrected, log

        return midi, None
