// Violin1Agent — Role: Concertmaster (StringsGroup · MIDI Channel 1)
agent_id("violin_1").
my_role("Concertmaster").
midi_channel(1).

{ include("musician_common.asl") }

// Role-specific BDI compensation plan ([JCM-07 / 1-A]): inspect SheetMusicArtifact & add strong-beat double-stops
+!select_bdi_comp_strategy(Measure, Targets, "double_stop_v2",
    "Violin2 failed — adding double-stop harmony on strong beats!")
    : .substring("violin_2", Targets)
    <- query_part_meta("violin_2", Measure, VoiceRole, NoteCount);
       .print("[Violin1Agent/BDI] SheetMusicArtifact(", VoiceRole, ", ", NoteCount, " notes) -> strategy: double_stop_v2").
+!select_bdi_comp_strategy(_, _, "auto", "").
