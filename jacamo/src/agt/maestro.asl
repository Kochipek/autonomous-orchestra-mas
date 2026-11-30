// Jason (AgentSpeak) — Maestro (Conductor) BDI Ajanı
// Rol: conductor | Görev: sync_tempo, dynamic_expression, compensate_failure

conductor_mood(serene).
current_bpm(72).

+tick(Measure, BPM) : true
    <- ?acoustic_summary(Measure - 1, Violin1Vol, Violin2Vol, PianoVol, CelloVol);
       !check_crisis(Measure, Violin1Vol, BPM);
       !evaluate_expression(Measure, Violin1Vol, PianoVol, CelloVol).

+!check_crisis(Measure, 0, BPM) : not crisis_active
    <- +crisis_active;
       NewBPM = math.round(BPM * 0.96);
       .print("[Maestro] KRİZ ALGILANDI (Ölçü ", Measure, "): 1. Keman sustu! Tempo %4 düşürülüyor -> ", NewBPM, " BPM.");
       set_tempo(NewBPM);
       publish_directive(Measure, compensate_failure, "1. Keman sustu! Piyano sağ el ana melodiyi devralsın, tempo %4 düşürüldü.");
       .broadcast(tell, obligation(compensate_failure, Measure)).

+!check_crisis(Measure, Vol, BPM) : Vol > 0 & crisis_active
    <- -crisis_active;
       ?initial_bpm(BaseBPM);
       set_tempo(BaseBPM);
       publish_directive(Measure, normal, "1. Keman geri döndü, normal partisyona dönülüyor.");
       .broadcast(untell, obligation(compensate_failure, _)).

+!check_crisis(_, _, _) <- true.

+!evaluate_expression(Measure, V1, P, C) : (Measure mod 8) == 0
    <- publish_directive(Measure, crescendo, "Gerilimi artır, dramatik ve tutkulu bir geçiş yap.");
       .broadcast(tell, dynamic_directive(crescendo, Measure)).

+!evaluate_expression(Measure, V1, P, C) : true
    <- publish_directive(Measure, steady, "Dengeli ve akıcı barok ifadeyi koru.").
