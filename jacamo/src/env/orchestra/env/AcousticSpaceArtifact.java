package orchestra.env;

import cartago.*;
import java.util.*;

/**
 * CArtAgO AcousticSpaceArtifact (Live JaCaMo 1.3.1 JVM).
 * Shared concert hall acoustic memory observed by MaestroAgent and all 4 MusicianAgents.
 * - Maintains acoustic_levels(Measure, V1, V2, Piano, Cello)
 * - Broadcasts maestro_ready(...) ObsProperty to trigger parallel BDI MusicianAgents
 * - Synchronizes decisions back to FastAPI (HarmonyGuardian + PriorityQueue + WebAudioEngine)
 */
public class AcousticSpaceArtifact extends Artifact {

    private String bridgeUrl = "http://127.0.0.1:8000";
    private int v1Vel = 76;
    private int v2Vel = 68;
    private int pianoVel = 66;
    private int celloVel = 74;

    private static final Map<String, String[]> COMP_PRIORITY = Map.of(
        "violin_1", new String[]{"piano", "violin_2"},
        "violin_2", new String[]{"piano", "violin_1"},
        "cello",    new String[]{"piano", "violin_2"},
        "piano",    new String[]{"cello", "violin_2"}
    );

    @OPERATION
    public void init(String url) {
        if (url != null && !url.isBlank()) {
            this.bridgeUrl = url;
        }
        defineObsProperty("acoustic_levels", 0, v1Vel, v2Vel, pianoVel, celloVel);
        // maestro_ready(Seq, Measure, Mood, Directive, TargetBpm, CrisisActive, CompPlanStr, HarmonicContext, IsCadenza, FaultedCsv, DeadlineMs)
        defineObsProperty("maestro_ready", 0, 0, "serene", "Ready", 72.0, "false", "", "D Major (I) -> A Major (V)", "false", "", 3000.0);
        System.out.println("[JaCaMo CArtAgO] AcousticSpaceArtifact initialized.");
    }

    @OPERATION
    public void reset_hall_levels() {
        v1Vel = 76;
        v2Vel = 68;
        pianoVel = 66;
        celloVel = 74;
        getObsProperty("acoustic_levels").updateValues(0, v1Vel, v2Vel, pianoVel, celloVel);
    }

    /**
     * Resolves Moise+ compensate_failure mapping based on silent agents perceived in AcousticSpaceArtifact.
     * Returns compPlanStr like "violin_1=piano;cello=piano" and count of silent agents.
     */
    @OPERATION
    public void compute_compensation_plan(
        int measure,
        int v1,
        int v2,
        int p,
        int c,
        String faultedCsv,
        OpFeedbackParam<String> outCompPlan,
        OpFeedbackParam<Integer> outSilentCount,
        OpFeedbackParam<String> outSilentCsv
    ) {
        Set<String> silent = new LinkedHashSet<>();
        if (measure > 1) {
            if (v1 == 0) silent.add("violin_1");
            if (v2 == 0) silent.add("violin_2");
            if (p == 0)  silent.add("piano");
            if (c == 0)  silent.add("cello");
        }

        Set<String> faultedNow = new HashSet<>();
        if (faultedCsv != null && !faultedCsv.isBlank()) {
            for (String item : faultedCsv.split(",")) {
                if (!item.isBlank()) faultedNow.add(item.trim());
            }
        }

        Set<String> healthy = new HashSet<>(Arrays.asList("violin_1", "violin_2", "piano", "cello"));
        healthy.removeAll(silent);
        healthy.removeAll(faultedNow);

        List<String> pairs = new ArrayList<>();
        for (String missing : silent) {
            String[] candidates = COMP_PRIORITY.getOrDefault(missing, new String[0]);
            for (String cand : candidates) {
                if (healthy.contains(cand)) {
                    pairs.add(missing + "=" + cand);
                    break;
                }
            }
        }

        outCompPlan.set(String.join(";", pairs));
        outSilentCount.set(silent.size());
        outSilentCsv.set(String.join(",", silent));
    }

    /**
     * Helper used by each MusicianAgent to check if it is faulted and which peers it must cover.
     */
    @OPERATION
    public void parse_agent_duty(
        String agentId,
        String faultedCsv,
        String compPlanStr,
        OpFeedbackParam<String> outIsFaulted,
        OpFeedbackParam<String> outCompTargetsCsv
    ) {
        boolean isFaulted = false;
        if (faultedCsv != null && !faultedCsv.isBlank()) {
            for (String item : faultedCsv.split(",")) {
                if (agentId.equals(item.trim())) {
                    isFaulted = true;
                    break;
                }
            }
        }

        List<String> targets = new ArrayList<>();
        if (compPlanStr != null && !compPlanStr.isBlank()) {
            for (String pair : compPlanStr.split(";")) {
                String[] kv = pair.split("=");
                if (kv.length == 2 && agentId.equals(kv[1].trim())) {
                    targets.add(kv[0].trim());
                }
            }
        }
        outIsFaulted.set(isFaulted ? "true" : "false");
        outCompTargetsCsv.set(String.join(",", targets));
    }

    /**
     * Called by MaestroAgent after BDI deliberation:
     * 1) Posts Maestro decision to FastAPI so MetronomeArtifact locks BPM & measure timestamps.
     * 2) Updates maestro_ready ObsProperty so all 4 Jason MusicianAgents wake up concurrently!
     */
    @OPERATION
    public void publish_maestro_decision(
        int seq,
        int measure,
        String mood,
        String directive,
        double targetBpm,
        String crisisActive,
        String compPlanStr,
        String reasoning,
        String harmonicContext,
        String isCadenza,
        String faultedCsv,
        double deadlineMs,
        double totalMs
    ) {
        try {
            String json = "{"
                + "\"seq\":" + seq
                + ",\"measure\":" + measure
                + ",\"mood\":\"" + BridgeHttp.esc(mood) + "\""
                + ",\"directive\":\"" + BridgeHttp.esc(directive) + "\""
                + ",\"target_bpm\":" + targetBpm
                + ",\"crisis_active\":" + ("true".equals(crisisActive) ? "true" : "false")
                + ",\"comp_plan\":\"" + BridgeHttp.esc(compPlanStr) + "\""
                + ",\"reasoning\":\"" + BridgeHttp.esc(reasoning) + "\""
                + ",\"total_ms\":" + totalMs
                + "}";
            BridgeHttp.postJson(bridgeUrl + "/api/jacamo/maestro_decision", json, 4);
        } catch (Exception e) {
            System.err.println("[JaCaMo] Failed posting maestro_decision: " + e.getMessage());
        }

        // Wake up all 4 Jason MusicianAgents via CArtAgO Observable Property!
        getObsProperty("maestro_ready").updateValues(
            seq, measure, mood, directive, targetBpm, crisisActive, compPlanStr, harmonicContext, isCadenza, faultedCsv, deadlineMs
        );
    }

    /**
     * Called by each MusicianAgent after BDI + LLM deliberation.
     * Submits decision to Python (HarmonyGuardian + PriorityQueue) and updates AcousticSpaceArtifact velocity memory.
     */
    @OPERATION
    public void submit_musician_decision(
        int seq,
        String agentId,
        String role,
        int measure,
        String velDelta,
        String articulation,
        int octaveShift,
        String ornamentation,
        String reasoning,
        String source,
        double llmMs,
        double totalMs,
        String isFaulted,
        String compTargetsCsv
    ) {
        int avgVel = 0;
        try {
            String json = "{"
                + "\"seq\":" + seq
                + ",\"agent\":\"" + BridgeHttp.esc(agentId) + "\""
                + ",\"role\":\"" + BridgeHttp.esc(role) + "\""
                + ",\"measure\":" + measure
                + ",\"velocity_adjustment\":\"" + BridgeHttp.esc(velDelta) + "\""
                + ",\"articulation\":\"" + BridgeHttp.esc(articulation) + "\""
                + ",\"octave_shift\":" + octaveShift
                + ",\"ornamentation\":\"" + BridgeHttp.esc(ornamentation) + "\""
                + ",\"reasoning\":\"" + BridgeHttp.esc(reasoning) + "\""
                + ",\"source\":\"" + BridgeHttp.esc(source) + "\""
                + ",\"llm_ms\":" + llmMs
                + ",\"total_ms\":" + totalMs
                + ",\"faulted\":" + ("true".equals(isFaulted) ? "true" : "false")
                + ",\"comp_targets\":\"" + BridgeHttp.esc(compTargetsCsv) + "\""
                + "}";
            String resp = BridgeHttp.postJson(bridgeUrl + "/api/jacamo/musician_decision", json, 4);
            Map<String, String> data = BridgeHttp.parseFlatJson(resp);
            avgVel = BridgeHttp.getInt(data, "avg_velocity", "true".equals(isFaulted) ? 0 : 72);
        } catch (Exception e) {
            System.err.println("[JaCaMo] Failed posting musician_decision for " + agentId + ": " + e.getMessage());
        }

        if ("violin_1".equals(agentId)) v1Vel = avgVel;
        else if ("violin_2".equals(agentId)) v2Vel = avgVel;
        else if ("piano".equals(agentId)) pianoVel = avgVel;
        else if ("cello".equals(agentId)) celloVel = avgVel;

        getObsProperty("acoustic_levels").updateValues(measure, v1Vel, v2Vel, pianoVel, celloVel);
    }
}
