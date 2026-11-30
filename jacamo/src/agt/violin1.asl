// Jason (AgentSpeak) — 1. Keman (Concertmaster) BDI Ajanı
// Rol: concertmaster | İzin: Cadenza ölçülerinde süsleme notası (ornamentation)

+tick(Measure, BPM) : not fault_injected & current_role(concertmaster) & conductor_mood(Mood)
    <- ?my_score(violin_1, Measure, BaseNotes);
       ?acoustic_summary(Measure - 1, _, _, PianoVol, CelloVol);
       consult_llm_interpretation(violin_1, Measure, Mood, PianoVol, CelloVol, BaseNotes, InterpretedNotes);
       play_measure(violin_1, Measure, InterpretedNotes);
       update_acoustic_space(violin_1, Measure, InterpretedNotes).

+tick(Measure, BPM) : fault_injected
    <- .print("[Violin 1] ARIZA AKTİF: Tel koptu, ölçü ", Measure, " sessiz geçiliyor.");
       update_acoustic_space(violin_1, Measure, []).

+dynamic_directive(crescendo, StartMeasure)
    <- +obligation(increase_velocity, 15, StartMeasure + 2).
