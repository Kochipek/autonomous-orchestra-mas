// PianoAgent — Role: SectionLeader (HarmonyKeysGroup · MIDI Channel 0)
agent_id("piano").
my_role("SectionLeader").
midi_channel(0).

{ include("musician_common.asl") }

// Role-specific BDI compensation plans ([JCM-07 / 1-A]): supports single & multi-target combinations
+!select_bdi_comp_strategy(Measure, Targets, "simplify_left_take_v1+octave_bass_cover",
    "Violin1 & Cello silent — I must cover lead melody & octave bass!")
    : .substring("violin_1", Targets) & .substring("cello", Targets)
    <- query_part_meta("violin_1", Measure, _, _);
       query_part_meta("cello", Measure, _, _);
       .print("[PianoAgent/BDI] Dual crisis -> strategy: simplify_left_take_v1+octave_bass_cover").

+!select_bdi_comp_strategy(Measure, Targets, "simplify_left_take_v1+piano_add_v2",
    "Violin1 & Violin2 silent — I must cover both lead & canon voices!")
    : .substring("violin_1", Targets) & .substring("violin_2", Targets)
    <- query_part_meta("violin_1", Measure, _, _);
       query_part_meta("violin_2", Measure, _, _);
       .print("[PianoAgent/BDI] Dual crisis -> strategy: simplify_left_take_v1+piano_add_v2").

+!select_bdi_comp_strategy(Measure, Targets, "simplify_left_take_v1",
    "Violin1 failed — I must simplify left hand & cover lead melody!")
    : .substring("violin_1", Targets)
    <- query_part_meta("violin_1", Measure, VoiceRole, NoteCount);
       .print("[PianoAgent/BDI] SheetMusicArtifact(", VoiceRole, ", ", NoteCount, " notes) -> strategy: simplify_left_take_v1").

+!select_bdi_comp_strategy(Measure, Targets, "octave_bass_cover",
    "Cello failed — I must double the bass line in left hand!")
    : .substring("cello", Targets)
    <- query_part_meta("cello", Measure, VoiceRole, NoteCount);
       .print("[PianoAgent/BDI] SheetMusicArtifact(", VoiceRole, ", ", NoteCount, " notes) -> strategy: octave_bass_cover").

+!select_bdi_comp_strategy(Measure, Targets, "piano_add_v2",
    "Violin2 failed — I must weave the canon melody into upper register!")
    : .substring("violin_2", Targets)
    <- query_part_meta("violin_2", Measure, VoiceRole, NoteCount);
       .print("[PianoAgent/BDI] SheetMusicArtifact(", VoiceRole, ", ", NoteCount, " notes) -> strategy: piano_add_v2").

+!select_bdi_comp_strategy(_, _, "auto", "").
