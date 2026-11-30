// Jason (AgentSpeak) — Piyano (SectionLeader / Kriz Telafi Ajanı) BDI Ajanı
// Rol: section_leader (HarmonyKeysGroup) | Zorunluluk: compensate_failure

+tick(Measure, BPM) : obligation(compensate_failure, _) & conductor_mood(Mood)
    <- ?my_score(piano, Measure, BaseNotes);
       ?my_score(violin_1, Measure, MissingMelody);
       .print("[Piano] Moise+ compensate_failure AKTİF: Orta register sadeleştirilip 1. Keman melodisi sağ ele alınıyor.");
       merge_compensation_melody(BaseNotes, MissingMelody, CompensatedNotes);
       play_measure(piano, Measure, CompensatedNotes);
       update_acoustic_space(piano, Measure, CompensatedNotes).

+tick(Measure, BPM) : not obligation(compensate_failure, _) & conductor_mood(Mood)
    <- ?my_score(piano, Measure, BaseNotes);
       ?acoustic_summary(Measure - 1, Violin1Vol, _, _, CelloVol);
       consult_llm_interpretation(piano, Measure, Mood, Violin1Vol, CelloVol, BaseNotes, InterpretedNotes);
       play_measure(piano, Measure, InterpretedNotes);
       update_acoustic_space(piano, Measure, InterpretedNotes).
