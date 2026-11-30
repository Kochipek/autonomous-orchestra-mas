// Shared Jason (AgentSpeak) BDI Plan Library for all 4 Musician Agents
// Included by violin1.asl, violin2.asl, piano.asl, cello.asl

{ include("lib/common-cartago.asl") }
{ include("lib/common-moise.asl") }
{ include("lib/org-obedient.asl") }

// Automatically triggered in parallel across all 4 agents when AcousticSpaceArtifact updates maestro_ready/11
+maestro_ready(Seq, Measure, Mood, Directive, TargetBpm, CrisisActive, CompPlan, Harmony, IsCadenza, FaultedCsv, DeadlineMs)
    : Seq > 0 & Measure > 0
    <- ?agent_id(Me);
       ?my_role(Role);
       ?bridge_url(Url);
       ?acoustic_levels(_, V1, V2, P, C);
       parse_agent_duty(Me, FaultedCsv, CompPlan, IsFaulted, CompTargets);
       !perform_measure(
           Seq, Me, Role, Url, Measure, Mood, Directive, Harmony, IsCadenza, DeadlineMs,
           V1, V2, P, C, IsFaulted, CompTargets
       ).

// FAULTED BRANCH: Agent publishes velocity=0 to AcousticSpaceArtifact
+!perform_measure(
    Seq, Me, Role, _, Measure, _, _, _, _, _,
    _, _, _, _, "true", _
)
    <- .print("[", Me, "/Jason] M", Measure, " FAULTED -> reporting velocity=0 to AcousticSpaceArtifact");
       .concat("[Jason BDI ", Me, "] Fault injected — silent on Measure ", Measure, " (AcousticSpaceArtifact velocity=0).", FReason);
       submit_musician_decision(Seq, Me, Role, Measure, "-100", "silent_fault", 0, "none", FReason, "fault", 0.0, 4.0, "true", "").

// HEALTHY / COMPENSATING BRANCH: Check Moise+ Cadenza permission -> consult LLM in parallel -> submit decision
+!perform_measure(
    Seq, Me, Role, Url, Measure, Mood, Directive, Harmony, IsCadenza, DeadlineMs,
    V1, V2, P, C, "false", CompTargets
)
    <- !check_cadenza_perm(Role, IsCadenza, CanOrn);
       orchestra.consult_llm(
           Url, Me, Role, Measure, Mood, Directive, Harmony,
           V1, V2, P, C, CanOrn, CompTargets, DeadlineMs,
           VelDelta, Art, Oct, Orn, Reason, Src, LlmMs
       );
       TotalMs = LlmMs + 8.0;
       submit_musician_decision(Seq, Me, Role, Measure, VelDelta, Art, Oct, Orn, Reason, Src, LlmMs, TotalMs, "false", CompTargets).

// Moise+ Permission rule: Only Concertmaster may ornament during Cadenza
+!check_cadenza_perm("Concertmaster", "true", "true").
+!check_cadenza_perm(_, _, "false").

// Moise+ perform_piece scheme goals for musician missions
+!sync_tempo         <- ?agent_id(Me); .print("[", Me, "/Moise+] Fulfilled scheme goal: sync_tempo").
+!play_theme         <- ?agent_id(Me); .print("[", Me, "/Moise+] Fulfilled scheme goal: play_theme").
+!provide_bass       <- ?agent_id(Me); .print("[", Me, "/Moise+] Fulfilled scheme goal: provide_bass").
+!cadenza_ornament   <- ?agent_id(Me); .print("[", Me, "/Moise+] Fulfilled scheme goal: cadenza_ornament").
+!compensate_failure <- ?agent_id(Me); .print("[", Me, "/Moise+] Fulfilled scheme goal: compensate_failure").
+!execute_concert    <- true.
