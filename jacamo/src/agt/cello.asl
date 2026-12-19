// CelloAgent — Role: Instrumentalist (StringsGroup · MIDI Channel 2)
agent_id("cello").
my_role("Instrumentalist").
midi_channel(2).

{ include("musician_common.asl") }

// Role-specific BDI compensation plan ([JCM-07 / 1-A]): add broken-chord 5th & octave arpeggio over ground bass
+!select_bdi_comp_strategy(Measure, Targets, "broken_chord_arpeggio",
    "Piano failed — adding broken-chord arpeggios over ground bass!")
    : .substring("piano", Targets)
    <- query_part_meta("piano", Measure, VoiceRole, NoteCount);
       .print("[CelloAgent/BDI] SheetMusicArtifact(", VoiceRole, ", ", NoteCount, " notes) -> strategy: broken_chord_arpeggio").
+!select_bdi_comp_strategy(_, _, "auto", "").
