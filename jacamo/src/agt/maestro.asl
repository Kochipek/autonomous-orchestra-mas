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

// React automatically when CArtAgO MetronomeArtifact updates observable property tick/10
+tick(Seq, Measure, Bpm, BaseBpm, DeadlineMs, Harmony, IsCadenza, ForcedDir, FaultedCsv, ReadyCsv)
    : Seq > 0 & Measure > 0
    <- sync_live_levels(Measure, FaultedCsv, ReadyCsv, V1, V2, P, C);
       compute_compensation_plan(Measure, V1, V2, P, C, ReadyCsv, CompPlan, SilentCount, SilentCsv);
       !deliberate_and_publish(
           Seq, Measure, BaseBpm, DeadlineMs, Harmony, IsCadenza, ForcedDir, FaultedCsv,
           V1, V2, P, C, CompPlan, SilentCount, SilentCsv
       ).

// Synchronous level read/reset eliminates Measure 1 async percept race ([JCM-03])
+!read_or_reset_levels(1, V1, V2, P, C)
    <- reset_hall_levels(V1, V2, P, C).
+!read_or_reset_levels(_, V1, V2, P, C)
    <- read_hall_levels(V1, V2, P, C).

// CASE 0: MaestroAgent incapacitated (stomach ache) -> announce halt in AcousticSpaceArtifact
+!deliberate_and_publish(
    Seq, Measure, BaseBpm, DeadlineMs, Harmony, IsCadenza, "maestro_unwell", FaultedCsv,
    _, _, _, _, _, _, _
)
    <- Dir = "MaestroAgent unwell (stomach ache) — stopped conducting; musicians must halt independently.";
       Reason = "Stomach ache! Stopping baton — cannot conduct until recovery.";
       .print("[MaestroAgent/Jason] M", Measure, " MAESTRO UNWELL -> halting baton");
       publish_maestro_decision(Seq, Measure, "maestro_unwell", Dir, BaseBpm, "true", "", Reason, Harmony, IsCadenza, FaultedCsv, DeadlineMs, 12.0).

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

// CASE 2A: Quorum Breached (3+ silent instruments -> healthy < 2 -> HOLD/STANDBY [SYNC-06 / 9-A])
+!deliberate_and_publish(
    Seq, Measure, BaseBpm, DeadlineMs, Harmony, IsCadenza, _, FaultedCsv,
    _, _, _, _, _, SilentCount, SilentCsv
) : SilentCount >= 3
    <- .concat("MaestroAgent HOLD / STANDBY (Quorum < 2): ", SilentCsv, " silent; waiting until >= 2 musicians recover.", Dir);
       .concat("[Jason BDI MaestroAgent] Ensemble quorum (<2 healthy) breached (", SilentCsv, " silent). Issuing HOLD until recovery.", Reason);
       .print("[MaestroAgent/Jason] M", Measure, " QUORUM HOLD -> ", SilentCsv);
       publish_maestro_decision(Seq, Measure, "quorum_hold", Dir, BaseBpm, "true", "", Reason, Harmony, IsCadenza, FaultedCsv, DeadlineMs, 16.0).

// CASE 2B: Dual-instrument crisis (2 silent instruments, quorum intact -> -7% tempo)
+!deliberate_and_publish(
    Seq, Measure, BaseBpm, DeadlineMs, Harmony, IsCadenza, _, FaultedCsv,
    _, _, _, _, CompPlan, 2, SilentCsv
)
    <- TargetBpm = math.round(BaseBpm * 0.93 * 10) / 10;
       set_tempo(TargetBpm);
       .concat("Multi-Agent Crisis (", SilentCsv, " silent): Moise+ compensate_failure [", CompPlan, "]. Tempo ", TargetBpm, " BPM.", Dir);
       .concat("[Jason BDI MaestroAgent] Perceived 2 silent agents (", SilentCsv, ") in AcousticSpaceArtifact; dynamic compensation plan [", CompPlan, "] at ", TargetBpm, " BPM (-7%).", Reason);
       .print("[MaestroAgent/Jason] M", Measure, " DUAL-CRISIS -> ", CompPlan, " @ ", TargetBpm, " BPM");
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
    "Persistent dramatic expression active (select Normal to return).",
    "[Jason BDI MaestroAgent] Enforcing persistent dramatic expression mood.").

+!choose_expression(CycleM, _, _, _, _, _, _, "dramatic",
    "Climax variation: dramatic and expressive baroque phrasing.",
    "[Jason BDI MaestroAgent] Climax variation (Measures 13-14) dramatic cue.")
    : CycleM == 13 | CycleM == 14.

+!choose_expression(_, "true", _, _, _, _, _, "cadenza",
    "Cadenza window open: Concertmaster (Violin1Agent) permitted to add ornamentations.",
    "[Jason BDI MaestroAgent] Moise+ n_cadenza_perm permission active for Concertmaster.").

+!choose_expression(8, _, "none", _, _, _, _, "crescendo",
    "Measure 8 transition: begin 2-measure crescendo (+15 velocity obligation).",
    "[Jason BDI MaestroAgent] Triggered scheduled variation transition crescendo.").

+!choose_expression(_, _, "forte_plateau", _, _, _, _, "forte_plateau",
    "Holding forte dynamic plateau (+16 velocity) per classical notation until Normal or Diminuendo.",
    "[Jason BDI MaestroAgent] Maintaining reached forte plateau (+16).").

+!choose_expression(_, _, "piano_plateau", _, _, _, _, "piano_plateau",
    "Holding soft piano plateau (-14 velocity) per classical notation until Normal or Crescendo.",
    "[Jason BDI MaestroAgent] Maintaining reached piano plateau (-14).").

+!choose_expression(_, _, _, V1, V2, P, C, "serene",
    "Maintain steady baroque phrasing and ensemble balance.",
    Reason)
    <- .concat("[Jason BDI MaestroAgent] AcousticSpaceArtifact balanced (V1:", V1, ", V2:", V2, ", P:", P, ", C:", C, ").", Reason).
