// Jason (AgentSpeak) — MaestroAgent (Role: Conductor · OrchestraGroup)
// Runs live inside JaCaMo 1.3.1 JVM with CArtAgO Artifacts & Moise+ Organisation

{ include("lib/common-cartago.asl") }
{ include("lib/common-moise.asl") }
{ include("lib/org-obedient.asl") }

!init_maestro.

+!init_maestro
    <- .print("[MaestroAgent/Jason] Ready on JaCaMo 1.3.1 JVM (Role: conductor).").

// Moise+ perform_piece scheme goals for m_conduct mission
+!sync_tempo         <- .print("[MaestroAgent/Moise+] Fulfilled scheme goal: sync_tempo").
+!dynamic_expression <- .print("[MaestroAgent/Moise+] Fulfilled scheme goal: dynamic_expression").
+!compensate_failure <- .print("[MaestroAgent/Moise+] Fulfilled scheme goal: compensate_failure").
+!execute_concert    <- .print("[MaestroAgent/Moise+] Fulfilled scheme goal: execute_concert").

// React automatically when CArtAgO MetronomeArtifact updates observable property tick/9
+tick(Seq, Measure, Bpm, BaseBpm, DeadlineMs, Harmony, IsCadenza, ForcedDir, FaultedCsv)
    : Seq > 0 & Measure > 0
    <- !maybe_reset(Measure);
       ?acoustic_levels(_, V1, V2, P, C);
       compute_compensation_plan(Measure, V1, V2, P, C, FaultedCsv, CompPlan, SilentCount, SilentCsv);
       !deliberate_and_publish(
           Seq, Measure, BaseBpm, DeadlineMs, Harmony, IsCadenza, ForcedDir, FaultedCsv,
           V1, V2, P, C, CompPlan, SilentCount, SilentCsv
       ).

+!maybe_reset(1)
    <- reset_hall_levels.
+!maybe_reset(_) <- true.

// CASE 1: Crisis detected in AcousticSpaceArtifact (1 silent instrument -> -4% tempo)
+!deliberate_and_publish(
    Seq, Measure, BaseBpm, DeadlineMs, Harmony, IsCadenza, _, FaultedCsv,
    _, _, _, _, CompPlan, 1, SilentCsv
)
    <- TargetBpm = math.round(BaseBpm * 0.96 * 10) / 10;
       set_tempo(TargetBpm);
       .concat("Crisis Recovery (", SilentCsv, " silent in AcousticSpaceArtifact): Moise+ compensate_failure [", CompPlan, "]. Tempo ", TargetBpm, " BPM.", Dir);
       .concat("[Jason BDI MaestroAgent] Perceived velocity=0 for ", SilentCsv, " via CArtAgO AcousticSpaceArtifact; activated compensate_failure (", CompPlan, ") and reduced MetronomeArtifact by 4% to ", TargetBpm, " BPM.", Reason);
       .print("[MaestroAgent/Jason] M", Measure, " CRISIS -> ", CompPlan, " @ ", TargetBpm, " BPM");
       publish_maestro_decision(Seq, Measure, "crisis_recovery", Dir, TargetBpm, "true", CompPlan, Reason, Harmony, IsCadenza, FaultedCsv, DeadlineMs, 18.0).

// CASE 2: Multi-instrument crisis (2+ silent instruments -> -7% tempo)
+!deliberate_and_publish(
    Seq, Measure, BaseBpm, DeadlineMs, Harmony, IsCadenza, _, FaultedCsv,
    _, _, _, _, CompPlan, SilentCount, SilentCsv
) : SilentCount >= 2
    <- TargetBpm = math.round(BaseBpm * 0.93 * 10) / 10;
       set_tempo(TargetBpm);
       .concat("Multi-Agent Crisis (", SilentCsv, " silent): Moise+ compensate_failure [", CompPlan, "]. Tempo ", TargetBpm, " BPM.", Dir);
       .concat("[Jason BDI MaestroAgent] Perceived ", SilentCount, " silent agents (", SilentCsv, ") in AcousticSpaceArtifact; dynamic compensation plan [", CompPlan, "] at ", TargetBpm, " BPM (-7%).", Reason);
       .print("[MaestroAgent/Jason] M", Measure, " MULTI-CRISIS -> ", CompPlan, " @ ", TargetBpm, " BPM");
       publish_maestro_decision(Seq, Measure, "crisis_recovery", Dir, TargetBpm, "true", CompPlan, Reason, Harmony, IsCadenza, FaultedCsv, DeadlineMs, 18.0).

// CASE 3: Healthy ensemble — evaluate Moise+ directives & musical structure
+!deliberate_and_publish(
    Seq, Measure, BaseBpm, DeadlineMs, Harmony, IsCadenza, ForcedDir, FaultedCsv,
    V1, V2, P, C, _, 0, _
)
    <- set_tempo(BaseBpm);
       CycleM = ((Measure - 1) mod 16) + 1;
       !choose_expression(CycleM, IsCadenza, ForcedDir, V1, V2, P, C, Mood, Dir, Reason);
       publish_maestro_decision(Seq, Measure, Mood, Dir, BaseBpm, "false", "", Reason, Harmony, IsCadenza, FaultedCsv, DeadlineMs, 16.0).

+!choose_expression(_, _, "crescendo", _, _, _, _, "crescendo",
    "Crescendo obligation: increase velocity by at least +15 over 2 measures.",
    "[Jason BDI MaestroAgent] Enforcing Moise+ crescendo obligation (+15 velocity).").

+!choose_expression(_, _, "diminuendo", _, _, _, _, "diminuendo",
    "Diminuendo obligation: taper dynamics smoothly over 2 measures.",
    "[Jason BDI MaestroAgent] Enforcing Moise+ diminuendo obligation.").

+!choose_expression(_, _, "dramatic", _, _, _, _, "dramatic",
    "Build dramatic tension with passionate articulation and heightened dynamics.",
    "[Jason BDI MaestroAgent] Issued dramatic expression directive.").

+!choose_expression(_, "true", _, _, _, _, _, "cadenza",
    "Cadenza window open: Concertmaster (Violin1Agent) permitted to add ornamentations.",
    "[Jason BDI MaestroAgent] Moise+ n_cadenza_perm permission active for Concertmaster.").

+!choose_expression(8, _, _, _, _, _, _, "crescendo",
    "Measure 8 transition: begin 2-measure crescendo (+15 velocity obligation).",
    "[Jason BDI MaestroAgent] Triggered scheduled variation transition crescendo.").

+!choose_expression(CycleM, _, _, _, _, _, _, "dramatic",
    "Climax variation: dramatic and expressive baroque phrasing.",
    "[Jason BDI MaestroAgent] Climax variation (Measures 13-14) dramatic cue.")
    : CycleM == 13 | CycleM == 14.

+!choose_expression(_, _, _, V1, V2, P, C, "serene",
    "Maintain steady baroque phrasing and ensemble balance.",
    Reason)
    <- .concat("[Jason BDI MaestroAgent] AcousticSpaceArtifact balanced (V1:", V1, ", V2:", V2, ", P:", P, ", C:", C, ").", Reason).
