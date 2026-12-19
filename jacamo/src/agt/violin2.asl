// Violin2Agent — Role: CanonLeader (StringsGroup · MIDI Channel 3)
agent_id("violin_2").
my_role("CanonLeader").
midi_channel(3).

{ include("musician_common.asl") }

// Role-specific BDI compensation plans ([JCM-07 / 1-A])
+!select_bdi_comp_strategy(Measure, Targets, "drop_canon_take_v1",
    "Violin1 & Piano failed — dropping canon to take lead melody!")
    : .substring("violin_1", Targets)
    <- query_part_meta("violin_1", Measure, VoiceRole, NoteCount);
       .print("[Violin2Agent/BDI] SheetMusicArtifact(", VoiceRole, ", ", NoteCount, " notes) -> strategy: drop_canon_take_v1").

+!select_bdi_comp_strategy(Measure, Targets, "violin2_cover_cello",
    "Cello failed — covering bass line safely above G3!")
    : .substring("cello", Targets)
    <- query_part_meta("cello", Measure, VoiceRole, NoteCount);
       .print("[Violin2Agent/BDI] SheetMusicArtifact(", VoiceRole, ", ", NoteCount, " notes) -> strategy: violin2_cover_cello").

+!select_bdi_comp_strategy(Measure, Targets, "chord_tone_fill",
    "Piano failed — sustaining chord-tone harmony fills!")
    : .substring("piano", Targets)
    <- query_part_meta("piano", Measure, VoiceRole, NoteCount);
       .print("[Violin2Agent/BDI] SheetMusicArtifact(", VoiceRole, ", ", NoteCount, " notes) -> strategy: chord_tone_fill").

+!select_bdi_comp_strategy(_, _, "auto", "").
