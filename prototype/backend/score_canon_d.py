from __future__ import annotations

from typing import Dict, List, Tuple
from .models import ChordSpec, NoteSpec

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# MIDI kanal atamaları (PDF Bölüm 5)
INSTRUMENT_CHANNELS: Dict[str, int] = {
    "piano": 0,     # Kanal 0: Konser Piyanosu
    "violin_1": 1,  # Kanal 1: Solo 1. Keman (Concertmaster)
    "cello": 2,     # Kanal 2: Çello (Ostinato Bas)
    "violin_2": 3,  # Kanal 3: 2. Keman (Kanonik Takip)
}


def midi_to_name(midi: int) -> str:
    octave = (midi // 12) - 1
    return f"{NOTE_NAMES[midi % 12]}{octave}"


# D Majör (Pachelbel - Canon in D) 4 ölçülük armonik döngü (her akor 2 vuruş = yarım nota)
# 16 ölçülük tam düzenleme bu 4 ölçülük ostinato üzerinde 4 varyasyon çevrimi olarak ilerler.
CANON_HARMONY_4BAR: Dict[int, List[ChordSpec]] = {
    1: [
        ChordSpec(beat=0.0, name="D Major", roman="I", pitch_classes=[2, 6, 9]),
        ChordSpec(beat=2.0, name="A Major", roman="V", pitch_classes=[9, 1, 4]),
    ],
    2: [
        ChordSpec(beat=0.0, name="B Minor", roman="vi", pitch_classes=[11, 2, 6]),
        ChordSpec(beat=2.0, name="F# Minor", roman="iii", pitch_classes=[6, 9, 1]),
    ],
    3: [
        ChordSpec(beat=0.0, name="G Major", roman="IV", pitch_classes=[7, 11, 2]),
        ChordSpec(beat=2.0, name="D Major", roman="I", pitch_classes=[2, 6, 9]),
    ],
    4: [
        ChordSpec(beat=0.0, name="G Major", roman="IV", pitch_classes=[7, 11, 2]),
        ChordSpec(beat=2.0, name="A Major", roman="V", pitch_classes=[9, 1, 4]),
    ],
}

# Çello: İkonik Canon in D Ostinato Bas (her 4 ölçüde bir tekrar eder)
CELLO_4BAR: Dict[int, List[NoteSpec]] = {
    1: [
        NoteSpec(beat=0.0, duration_beats=1.95, midi=50, velocity=76),  # D3
        NoteSpec(beat=2.0, duration_beats=1.95, midi=45, velocity=74),  # A2
    ],
    2: [
        NoteSpec(beat=0.0, duration_beats=1.95, midi=47, velocity=74),  # B2
        NoteSpec(beat=2.0, duration_beats=1.95, midi=42, velocity=72),  # F#2
    ],
    3: [
        NoteSpec(beat=0.0, duration_beats=1.95, midi=43, velocity=76),  # G2
        NoteSpec(beat=2.0, duration_beats=1.95, midi=38, velocity=74),  # D2
    ],
    4: [
        NoteSpec(beat=0.0, duration_beats=1.95, midi=43, velocity=76),  # G2
        NoteSpec(beat=2.0, duration_beats=1.95, midi=45, velocity=78),  # A2
    ],
}

# Piyano: Barok arpejli eşlik (sol el bas + orta register akor kırılımı)
PIANO_4BAR: Dict[int, List[NoteSpec]] = {
    1: [
        # D Major (beat 0..2)
        NoteSpec(beat=0.0, duration_beats=1.9, midi=50, velocity=66),
        NoteSpec(beat=0.0, duration_beats=0.9, midi=57, velocity=64),
        NoteSpec(beat=0.5, duration_beats=0.9, midi=62, velocity=66),
        NoteSpec(beat=1.0, duration_beats=0.9, midi=66, velocity=68),
        NoteSpec(beat=1.5, duration_beats=0.5, midi=62, velocity=62),
        # A Major (beat 2..4)
        NoteSpec(beat=2.0, duration_beats=1.9, midi=45, velocity=66),
        NoteSpec(beat=2.0, duration_beats=0.9, midi=57, velocity=64),
        NoteSpec(beat=2.5, duration_beats=0.9, midi=61, velocity=66),
        NoteSpec(beat=3.0, duration_beats=0.9, midi=64, velocity=68),
        NoteSpec(beat=3.5, duration_beats=0.5, midi=61, velocity=62),
    ],
    2: [
        # B Minor (beat 0..2)
        NoteSpec(beat=0.0, duration_beats=1.9, midi=47, velocity=65),
        NoteSpec(beat=0.0, duration_beats=0.9, midi=54, velocity=63),
        NoteSpec(beat=0.5, duration_beats=0.9, midi=59, velocity=65),
        NoteSpec(beat=1.0, duration_beats=0.9, midi=62, velocity=67),
        NoteSpec(beat=1.5, duration_beats=0.5, midi=59, velocity=61),
        # F# Minor (beat 2..4)
        NoteSpec(beat=2.0, duration_beats=1.9, midi=42, velocity=64),
        NoteSpec(beat=2.0, duration_beats=0.9, midi=54, velocity=62),
        NoteSpec(beat=2.5, duration_beats=0.9, midi=57, velocity=64),
        NoteSpec(beat=3.0, duration_beats=0.9, midi=61, velocity=66),
        NoteSpec(beat=3.5, duration_beats=0.5, midi=57, velocity=60),
    ],
    3: [
        # G Major (beat 0..2)
        NoteSpec(beat=0.0, duration_beats=1.9, midi=43, velocity=66),
        NoteSpec(beat=0.0, duration_beats=0.9, midi=55, velocity=64),
        NoteSpec(beat=0.5, duration_beats=0.9, midi=59, velocity=66),
        NoteSpec(beat=1.0, duration_beats=0.9, midi=62, velocity=68),
        NoteSpec(beat=1.5, duration_beats=0.5, midi=59, velocity=62),
        # D Major (beat 2..4)
        NoteSpec(beat=2.0, duration_beats=1.9, midi=50, velocity=66),
        NoteSpec(beat=2.0, duration_beats=0.9, midi=57, velocity=64),
        NoteSpec(beat=2.5, duration_beats=0.9, midi=62, velocity=66),
        NoteSpec(beat=3.0, duration_beats=0.9, midi=66, velocity=68),
        NoteSpec(beat=3.5, duration_beats=0.5, midi=62, velocity=62),
    ],
    4: [
        # G Major (beat 0..2)
        NoteSpec(beat=0.0, duration_beats=1.9, midi=43, velocity=67),
        NoteSpec(beat=0.0, duration_beats=0.9, midi=55, velocity=65),
        NoteSpec(beat=0.5, duration_beats=0.9, midi=59, velocity=67),
        NoteSpec(beat=1.0, duration_beats=0.9, midi=62, velocity=69),
        NoteSpec(beat=1.5, duration_beats=0.5, midi=59, velocity=63),
        # A Major (beat 2..4)
        NoteSpec(beat=2.0, duration_beats=1.9, midi=45, velocity=68),
        NoteSpec(beat=2.0, duration_beats=0.9, midi=57, velocity=66),
        NoteSpec(beat=2.5, duration_beats=0.9, midi=61, velocity=68),
        NoteSpec(beat=3.0, duration_beats=0.9, midi=64, velocity=72),
        NoteSpec(beat=3.5, duration_beats=0.5, midi=61, velocity=65),
    ],
}

# Piyano sadeleştirilmiş sol el (Kriz telafisinde orta register boşaltılır, sağ el 1. Kemanı devralır)
PIANO_SIMPLIFIED_LEFT_4BAR: Dict[int, List[NoteSpec]] = {
    1: [
        NoteSpec(beat=0.0, duration_beats=1.9, midi=50, velocity=64),
        NoteSpec(beat=0.0, duration_beats=1.9, midi=57, velocity=58),
        NoteSpec(beat=2.0, duration_beats=1.9, midi=45, velocity=64),
        NoteSpec(beat=2.0, duration_beats=1.9, midi=52, velocity=58),
    ],
    2: [
        NoteSpec(beat=0.0, duration_beats=1.9, midi=47, velocity=63),
        NoteSpec(beat=0.0, duration_beats=1.9, midi=54, velocity=57),
        NoteSpec(beat=2.0, duration_beats=1.9, midi=42, velocity=62),
        NoteSpec(beat=2.0, duration_beats=1.9, midi=49, velocity=57),
    ],
    3: [
        NoteSpec(beat=0.0, duration_beats=1.9, midi=43, velocity=64),
        NoteSpec(beat=0.0, duration_beats=1.9, midi=50, velocity=58),
        NoteSpec(beat=2.0, duration_beats=1.9, midi=50, velocity=64),
        NoteSpec(beat=2.0, duration_beats=1.9, midi=57, velocity=58),
    ],
    4: [
        NoteSpec(beat=0.0, duration_beats=1.9, midi=43, velocity=65),
        NoteSpec(beat=0.0, duration_beats=1.9, midi=50, velocity=59),
        NoteSpec(beat=2.0, duration_beats=1.9, midi=45, velocity=66),
        NoteSpec(beat=2.0, duration_beats=1.9, midi=52, velocity=60),
    ],
}

# 1. Keman (Concertmaster): 16 ölçülük Canon in D ana teması ve varyasyonları
VIOLIN1_16BAR: Dict[int, List[NoteSpec]] = {
    # Varyasyon 1 (Ölçü 1-4): İkonik yarım nota tema (F#5 - E5 | D5 - C#5 | B4 - A4 | B4 - C#5)
    1: [
        NoteSpec(beat=0.0, duration_beats=1.95, midi=78, velocity=78),  # F#5
        NoteSpec(beat=2.0, duration_beats=1.95, midi=76, velocity=76),  # E5
    ],
    2: [
        NoteSpec(beat=0.0, duration_beats=1.95, midi=74, velocity=76),  # D5
        NoteSpec(beat=2.0, duration_beats=1.95, midi=73, velocity=74),  # C#5
    ],
    3: [
        NoteSpec(beat=0.0, duration_beats=1.95, midi=71, velocity=75),  # B4
        NoteSpec(beat=2.0, duration_beats=1.95, midi=69, velocity=73),  # A4
    ],
    4: [
        NoteSpec(beat=0.0, duration_beats=1.95, midi=71, velocity=76),  # B4
        NoteSpec(beat=2.0, duration_beats=1.95, midi=73, velocity=79),  # C#5
    ],
    # Varyasyon 2 (Ölçü 5-8): Akıcı dörtlük tema
    5: [
        NoteSpec(beat=0.0, duration_beats=0.95, midi=74, velocity=80),  # D5
        NoteSpec(beat=1.0, duration_beats=0.95, midi=78, velocity=82),  # F#5
        NoteSpec(beat=2.0, duration_beats=0.95, midi=81, velocity=84),  # A5
        NoteSpec(beat=3.0, duration_beats=0.95, midi=76, velocity=78),  # E5
    ],
    6: [
        NoteSpec(beat=0.0, duration_beats=0.95, midi=74, velocity=80),  # D5
        NoteSpec(beat=1.0, duration_beats=0.95, midi=71, velocity=78),  # B4
        NoteSpec(beat=2.0, duration_beats=0.95, midi=73, velocity=79),  # C#5
        NoteSpec(beat=3.0, duration_beats=0.95, midi=69, velocity=76),  # A4
    ],
    7: [
        NoteSpec(beat=0.0, duration_beats=0.95, midi=71, velocity=78),  # B4
        NoteSpec(beat=1.0, duration_beats=0.95, midi=74, velocity=81),  # D5
        NoteSpec(beat=2.0, duration_beats=0.95, midi=78, velocity=82),  # F#5
        NoteSpec(beat=3.0, duration_beats=0.95, midi=74, velocity=79),  # D5
    ],
    8: [
        NoteSpec(beat=0.0, duration_beats=0.95, midi=79, velocity=82),  # G5
        NoteSpec(beat=1.0, duration_beats=0.95, midi=74, velocity=79),  # D5
        NoteSpec(beat=2.0, duration_beats=0.95, midi=76, velocity=82),  # E5
        NoteSpec(beat=3.0, duration_beats=0.95, midi=73, velocity=80),  # C#5
    ],
    # Varyasyon 3 (Ölçü 9-12): Parlak sekizlik arpej hareketi
    9: [
        NoteSpec(beat=0.0, duration_beats=0.48, midi=74, velocity=82),  # D5
        NoteSpec(beat=0.5, duration_beats=0.48, midi=78, velocity=80),  # F#5
        NoteSpec(beat=1.0, duration_beats=0.48, midi=81, velocity=84),  # A5
        NoteSpec(beat=1.5, duration_beats=0.48, midi=78, velocity=80),  # F#5
        NoteSpec(beat=2.0, duration_beats=0.48, midi=76, velocity=82),  # E5
        NoteSpec(beat=2.5, duration_beats=0.48, midi=73, velocity=79),  # C#5
        NoteSpec(beat=3.0, duration_beats=0.48, midi=76, velocity=83),  # E5
        NoteSpec(beat=3.5, duration_beats=0.48, midi=81, velocity=85),  # A5
    ],
    10: [
        NoteSpec(beat=0.0, duration_beats=0.48, midi=78, velocity=82),  # F#5
        NoteSpec(beat=0.5, duration_beats=0.48, midi=74, velocity=79),  # D5
        NoteSpec(beat=1.0, duration_beats=0.48, midi=71, velocity=80),  # B4
        NoteSpec(beat=1.5, duration_beats=0.48, midi=74, velocity=81),  # D5
        NoteSpec(beat=2.0, duration_beats=0.48, midi=73, velocity=80),  # C#5
        NoteSpec(beat=2.5, duration_beats=0.48, midi=69, velocity=77),  # A4
        NoteSpec(beat=3.0, duration_beats=0.48, midi=73, velocity=80),  # C#5
        NoteSpec(beat=3.5, duration_beats=0.48, midi=78, velocity=82),  # F#5
    ],
    11: [
        NoteSpec(beat=0.0, duration_beats=0.48, midi=79, velocity=83),  # G5
        NoteSpec(beat=0.5, duration_beats=0.48, midi=74, velocity=80),  # D5
        NoteSpec(beat=1.0, duration_beats=0.48, midi=71, velocity=80),  # B4
        NoteSpec(beat=1.5, duration_beats=0.48, midi=74, velocity=82),  # D5
        NoteSpec(beat=2.0, duration_beats=0.48, midi=78, velocity=84),  # F#5
        NoteSpec(beat=2.5, duration_beats=0.48, midi=74, velocity=80),  # D5
        NoteSpec(beat=3.0, duration_beats=0.48, midi=81, velocity=85),  # A5
        NoteSpec(beat=3.5, duration_beats=0.48, midi=78, velocity=82),  # F#5
    ],
    12: [
        NoteSpec(beat=0.0, duration_beats=0.48, midi=79, velocity=84),  # G5
        NoteSpec(beat=0.5, duration_beats=0.48, midi=83, velocity=86),  # B5
        NoteSpec(beat=1.0, duration_beats=0.48, midi=79, velocity=82),  # G5
        NoteSpec(beat=1.5, duration_beats=0.48, midi=74, velocity=80),  # D5
        NoteSpec(beat=2.0, duration_beats=0.48, midi=76, velocity=84),  # E5
        NoteSpec(beat=2.5, duration_beats=0.48, midi=81, velocity=86),  # A5
        NoteSpec(beat=3.0, duration_beats=0.48, midi=76, velocity=83),  # E5
        NoteSpec(beat=3.5, duration_beats=0.48, midi=73, velocity=81),  # C#5
    ],
    # Varyasyon 4 (Ölçü 13-16): Doruk & Cadenza (15-16. ölçüler doğaçlama/süsleme izni)
    13: [
        NoteSpec(beat=0.0, duration_beats=0.95, midi=86, velocity=86),  # D6
        NoteSpec(beat=1.0, duration_beats=0.48, midi=81, velocity=82),  # A5
        NoteSpec(beat=1.5, duration_beats=0.48, midi=78, velocity=82),  # F#5
        NoteSpec(beat=2.0, duration_beats=0.95, midi=85, velocity=86),  # C#6
        NoteSpec(beat=3.0, duration_beats=0.48, midi=81, velocity=82),  # A5
        NoteSpec(beat=3.5, duration_beats=0.48, midi=76, velocity=82),  # E5
    ],
    14: [
        NoteSpec(beat=0.0, duration_beats=0.95, midi=83, velocity=85),  # B5
        NoteSpec(beat=1.0, duration_beats=0.48, midi=78, velocity=81),  # F#5
        NoteSpec(beat=1.5, duration_beats=0.48, midi=74, velocity=80),  # D5
        NoteSpec(beat=2.0, duration_beats=0.95, midi=81, velocity=84),  # A5
        NoteSpec(beat=3.0, duration_beats=0.48, midi=78, velocity=81),  # F#5
        NoteSpec(beat=3.5, duration_beats=0.48, midi=73, velocity=80),  # C#5
    ],
    15: [
        NoteSpec(beat=0.0, duration_beats=0.95, midi=79, velocity=85),  # G5
        NoteSpec(beat=1.0, duration_beats=0.95, midi=83, velocity=87),  # B5
        NoteSpec(beat=2.0, duration_beats=0.95, midi=86, velocity=88),  # D6
        NoteSpec(beat=3.0, duration_beats=0.95, midi=81, velocity=84),  # A5
    ],
    16: [
        NoteSpec(beat=0.0, duration_beats=0.95, midi=79, velocity=86),  # G5
        NoteSpec(beat=1.0, duration_beats=0.95, midi=83, velocity=88),  # B5
        NoteSpec(beat=2.0, duration_beats=0.95, midi=81, velocity=89),  # A5
        NoteSpec(beat=3.0, duration_beats=0.95, midi=76, velocity=85),  # E5
    ],
}


def get_cycle_measure(measure: int) -> int:
    """1-indexed sonsuz ölçüyü 1..16 döngüsüne eşler."""
    return ((measure - 1) % 16) + 1


def get_bar4(measure: int) -> int:
    """1..4 armonik döngü ölçüsünü döndürür."""
    return ((measure - 1) % 4) + 1


def is_cadenza_measure(measure: int) -> bool:
    """15 ve 16. ölçüler (ve her döngünün son 2 ölçüsü) Cadenza süsleme penceresidir."""
    cm = get_cycle_measure(measure)
    return cm in (15, 16)


def get_chords_for_measure(measure: int) -> List[ChordSpec]:
    return CANON_HARMONY_4BAR[get_bar4(measure)]


def get_harmonic_context_str(measure: int) -> str:
    chords = get_chords_for_measure(measure)
    return " -> ".join(f"{c.name} ({c.roman})" for c in chords)


def get_base_notes(agent: str, measure: int, simplified_piano: bool = False) -> List[NoteSpec]:
    bar4 = get_bar4(measure)
    cm = get_cycle_measure(measure)

    if agent == "cello":
        return [n.model_copy() for n in CELLO_4BAR[bar4]]

    if agent == "piano":
        src = PIANO_SIMPLIFIED_LEFT_4BAR if simplified_piano else PIANO_4BAR
        return [n.model_copy() for n in src[bar4]]

    if agent == "violin_1":
        return [n.model_copy() for n in VIOLIN1_16BAR[cm]]

    if agent == "violin_2":
        # Gerçek Kanon: 2. Keman, 1. Keman'ın 4 ölçü gerisinden (bir varyasyon arkadan) takip eder!
        # İlk 4 ölçüde zarif armonik destek (3'lü aşağıda/orta ses), 5. ölçüden itibaren kanonik taklit.
        if measure <= 4:
            # Sıcak orta-keman armoni dolgusu (A4-A4 | F#4-F#4 | G4-F#4 | G4-E4)
            intro_notes: Dict[int, List[Tuple[float, float, int]]] = {
                1: [(0.0, 1.95, 69), (2.0, 1.95, 69)],
                2: [(0.0, 1.95, 66), (2.0, 1.95, 66)],
                3: [(0.0, 1.95, 67), (2.0, 1.95, 66)],
                4: [(0.0, 1.95, 67), (2.0, 1.95, 64)],
            }
            return [
                NoteSpec(beat=b, duration_beats=d, midi=m, velocity=68)
                for (b, d, m) in intro_notes[bar4]
            ]
        # Kanonik gecikme: 1. Keman'ın 4 ölçü önceki temasını 1 oktav / uygun register'da takip eder
        canon_cm = get_cycle_measure(measure - 4)
        notes = []
        for n in VIOLIN1_16BAR[canon_cm]:
            # 1. Keman ile tını ayrışması için çok tiz notaları kontrollü dengede tut
            midi_val = n.midi - 12 if n.midi >= 83 else n.midi
            notes.append(
                NoteSpec(
                    beat=n.beat,
                    duration_beats=n.duration_beats,
                    midi=midi_val,
                    velocity=max(58, n.velocity - 6),
                )
            )
        return notes

    return []
