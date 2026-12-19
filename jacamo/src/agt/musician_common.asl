// Shared Jason (AgentSpeak) BDI Plan Library for all 4 Musician Agents
// Included by violin1.asl, violin2.asl, piano.asl, cello.asl
// Uses real Moise+ organizational beliefs (play/3) for Cadenza permission ([ORG-01 / 2-A])
// and delegates compensation strategy selection to each agent's own BDI plans ([JCM-07 / 1-A]).

{ include("lib/common-cartago.asl") }
{ include("lib/common-moise.asl") }
{ include("lib/org-obedient.asl") }

// Automatically triggered in parallel across all 4 agents when AcousticSpaceArtifact updates maestro_ready/11
+maestro_ready(Seq, Measure, Mood, Directive, TargetBpm, CrisisActive, CompPlan, Harmony, IsCadenza, FaultedCsv, DeadlineMs)
    : Seq > 0 & Measure > 0
    <- ?agent_id(Me);
       ?my_role(Role);
       ?bridge_url(Url);
       read_hall_levels(V1, V2, P, C);
       parse_agent_duty(Me, FaultedCsv, CompPlan, IsFaulted, CompTargets);
       !perform_measure(
           Seq, Me, Role, Url, Measure, Mood, Directive, Harmony, IsCadenza, DeadlineMs,
           V1, V2, P, C, IsFaulted, CompTargets
       ).

// MAESTRO UNWELL BRANCH: Agent independently perceives MaestroAgent halted in AcousticSpaceArtifact & stops playing!
+!perform_measure(
    Seq, Me, Role, Url, Measure, "maestro_unwell", _, _, _, _,
    _, _, _, _, "false", _
)
    <- .print("[", Me, "/Jason] M", Measure, " Perceived MaestroAgent stopped -> halting my instrument (vel=0)!");
       .concat("Maestro stopped conducting — halting my instrument until Maestro recovers! [Jason BDI ", Me, "]", HReason);
       orchestra.submit_decision(Url, Seq, Me, Role, Measure, "-100", "maestro_halt", 0, "none", HReason, "maestro_halt", 0.0, 4.0, "true", "", "maestro_halt", AvgVel);
       record_agent_level(Measure, Me, AvgVel).

// FAULTED BRANCH: Agent publishes velocity=0 concurrently without locking AcousticSpaceArtifact
+!perform_measure(
    Seq, Me, Role, Url, Measure, _, _, _, _, _,
    _, _, _, _, "true", _
)
    <- .print("[", Me, "/Jason] M", Measure, " FAULTED -> reporting velocity=0 to AcousticSpaceArtifact");
       .concat("Faulted (vel=0) on Measure ", Measure, " — silent until repaired! [Jason BDI ", Me, "]", FReason);
       orchestra.submit_decision(Url, Seq, Me, Role, Measure, "-100", "silent_fault", 0, "none", FReason, "fault", 0.0, 4.0, "true", "", "silent_fault", AvgVel);
       record_agent_level(Measure, Me, AvgVel).

// HEALTHY / COMPENSATING BRANCH:
// 1) Check real Moise+ permission/role belief for Cadenza ([ORG-01 / 2-A])
// 2) Select role-specific BDI compensation strategy & own BDI plan thought ([JCM-07 / 1-A])
// 3) Consult LLM asynchronously -> submit decision asynchronously -> record velocity
+!perform_measure(
    Seq, Me, Role, Url, Measure, Mood, Directive, Harmony, IsCadenza, DeadlineMs,
    V1, V2, P, C, "false", CompTargets
)
    <- !check_moise_cadenza_perm(IsCadenza, CanOrn);
       !select_bdi_comp_strategy(Measure, CompTargets, CompStrategy, PlanThought);
       orchestra.consult_llm(
           Url, Me, Role, Measure, Mood, Directive, Harmony,
           V1, V2, P, C, CanOrn, CompTargets, DeadlineMs,
           VelDelta, Art, Oct, Orn, Reason, Src, LlmMs
       );
       !combine_bdi_thought(PlanThought, Reason, FinalReason);
       TotalMs = LlmMs + 8.0;
       orchestra.submit_decision(
           Url, Seq, Me, Role, Measure, VelDelta, Art, Oct, Orn, FinalReason, Src, LlmMs, TotalMs,
           "false", CompTargets, CompStrategy, AvgVel
       );
       record_agent_level(Measure, Me, AvgVel).

+!combine_bdi_thought("", Reason, Reason).
+!combine_bdi_thought(PlanThought, Reason, FinalReason)
    : PlanThought \== ""
    <- .concat(PlanThought, " | ", Reason, FinalReason).

// Moise+ Organizational Belief check for n_cadenza_perm (m_cadenza):
// Queries live Moise+ play(Ag, concertmaster, Group) belief adopted from orchestra-os.xml!
+!check_moise_cadenza_perm("true", "true")
    : .my_name(Ag) & play(Ag, concertmaster, _)
    <- true.
+!check_moise_cadenza_perm(_, "false").

// Default fallback strategy when no compensation targets are assigned
+!select_bdi_comp_strategy(_, "", "normal", "").

// Moise+ perform_piece scheme goals (strictly aligned with orchestra-os.xml)
+!sync_tempo         <- ?agent_id(Me); .print("[", Me, "/Moise+] Fulfilled scheme goal: sync_tempo").
+!dynamic_expression <- ?agent_id(Me); .print("[", Me, "/Moise+] Fulfilled scheme goal: dynamic_expression").
+!play_theme         <- ?agent_id(Me); .print("[", Me, "/Moise+] Fulfilled scheme goal: play_theme").
+!play_canon         <- ?agent_id(Me); .print("[", Me, "/Moise+] Fulfilled scheme goal: play_canon").
+!provide_harmony    <- ?agent_id(Me); .print("[", Me, "/Moise+] Fulfilled scheme goal: provide_harmony").
+!provide_bass       <- ?agent_id(Me); .print("[", Me, "/Moise+] Fulfilled scheme goal: provide_bass").
+!cadenza_ornament   <- ?agent_id(Me); .print("[", Me, "/Moise+] Fulfilled scheme goal: cadenza_ornament").
+!compensate_failure <- ?agent_id(Me); .print("[", Me, "/Moise+] Fulfilled scheme goal: compensate_failure").
+!execute_concert    <- true.
