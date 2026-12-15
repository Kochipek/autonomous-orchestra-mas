// PianoAgent — Role: SectionLeader (HarmonyKeysGroup · MIDI Channel 0)
agent_id("piano").
my_role("SectionLeader").
midi_channel(0).

{ include("musician_common.asl") }

// Role-specific BDI compensation plans ([JCM-07 / 1-A]): supports single & multi-target combinations
+!select_bdi_comp_strategy(Measure, Targets, "simplify_left_take_v1+octave_bass_cover")
    : .substring("violin_1", Targets) & .substring("cello", Targets)
    <- query_part_meta("violin_1", Measure, _, _);
       query_part_meta("cello", Measure, _, _);
       .print("[PianoAgent/BDI] Dual crisis -> strategy: simplify_left_take_v1+octave_bass_cover").

+!select_bdi_comp_strategy(Measure, Targets, "simplify_left_take_v1+piano_add_v2")
    : .substring("violin_1", Targets) & .substring("violin_2", Targets)
    <- query_part_meta("violin_1", Measure, _, _);
       query_part_meta("violin_2", Measure, _, _);
       .print("[PianoAgent/BDI] Dual crisis -> strategy: simplify_left_take_v1+piano_add_v2").

+!select_bdi_comp_strategy(Measure, Targets, "simplify_left_take_v1")
    : .substring("violin_1", Targets)
    <- query_part_meta("violin_1", Measure, VoiceRole, NoteCount);
       .print("[PianoAgent/BDI] SheetMusicArtifact(", VoiceRole, ", ", NoteCount, " notes) -> strategy: simplify_left_take_v1").

+!select_bdi_comp_strategy(Measure, Targets, "octave_bass_cover")
    : .substring("cello", Targets)
    <- query_part_meta("cello", Measure, VoiceRole, NoteCount);
       .print("[PianoAgent/BDI] SheetMusicArtifact(", VoiceRole, ", ", NoteCount, " notes) -> strategy: octave_bass_cover").

+!select_bdi_comp_strategy(Measure, Targets, "piano_add_v2")
    : .substring("violin_2", Targets)
    <- query_part_meta("violin_2", Measure, VoiceRole, NoteCount);
       .print("[PianoAgent/BDI] SheetMusicArtifact(", VoiceRole, ", ", NoteCount, " notes) -> strategy: piano_add_v2").

+!select_bdi_comp_strategy(_, _, "auto").
