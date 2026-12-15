package orchestra.env;

import cartago.*;
import java.util.*;

/**
 * CArtAgO AcousticSpaceArtifact (Live JaCaMo 1.3.1 JVM).
 * Shared concert hall acoustic memory observed by MaestroAgent and all 4 MusicianAgents.
 * - Maintains acoustic_levels(Measure, V1, V2, Piano, Cello)
 * - Supports clean stigmergic recovery handoff via readyCsv (eliminates 1-bar double melody overlap)
 * - Keeps artifact @OPERATIONs fast and non-blocking for musician submissions (HTTP handled via Jason Internal Action)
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

    /**
     * Resets acoustic hall levels on Measure 1 and directly outputs clean values to avoid async percept race ([JCM-03]).
     */
    @OPERATION
    public void reset_hall_levels(
        OpFeedbackParam<Integer> outV1,
        OpFeedbackParam<Integer> outV2,
        OpFeedbackParam<Integer> outP,
        OpFeedbackParam<Integer> outC
    ) {
        v1Vel = 76;
        v2Vel = 68;
        pianoVel = 66;
        celloVel = 74;
        getObsProperty("acoustic_levels").updateValues(0, v1Vel, v2Vel, pianoVel, celloVel);
        outV1.set(v1Vel);
        outV2.set(v2Vel);
        outP.set(pianoVel);
        outC.set(celloVel);
    }

    /**
     * Synchronizes concert hall acoustic levels with live mid-measure string snaps (faultedCsv -> vel=0)
     * and recovery handoffs (readyCsv -> restored baseline) for Option B pre-emptive re-buffering.
     */
    @OPERATION
    public void sync_live_levels(
        int measure,
        String faultedCsv,
        String readyCsv,
        OpFeedbackParam<Integer> outV1,
        OpFeedbackParam<Integer> outV2,
        OpFeedbackParam<Integer> outP,
        OpFeedbackParam<Integer> outC
    ) {
        if (measure <= 1) {
            v1Vel = 76;
            v2Vel = 68;
            pianoVel = 66;
            celloVel = 74;
        } else {
            if (readyCsv != null && !readyCsv.isBlank()) {
                for (String item : readyCsv.split(",")) {
                    String id = item.trim();
                    if ("violin_1".equals(id) && v1Vel == 0) v1Vel = 76;
                    else if ("violin_2".equals(id) && v2Vel == 0) v2Vel = 68;
                    else if ("piano".equals(id) && pianoVel == 0) pianoVel = 66;
                    else if ("cello".equals(id) && celloVel == 0) celloVel = 74;
                }
            }
            if (faultedCsv != null && !faultedCsv.isBlank()) {
                for (String item : faultedCsv.split(",")) {
                    String id = item.trim();
                    if ("violin_1".equals(id)) v1Vel = 0;
                    else if ("violin_2".equals(id)) v2Vel = 0;
                    else if ("piano".equals(id)) pianoVel = 0;
                    else if ("cello".equals(id)) celloVel = 0;
                }
            }
        }
        getObsProperty("acoustic_levels").updateValues(Math.max(0, measure - 1), v1Vel, v2Vel, pianoVel, celloVel);
        outV1.set(v1Vel);
        outV2.set(v2Vel);
        outP.set(pianoVel);
        outC.set(celloVel);
    }

    /**
     * Reads current synchronous hall levels directly from artifact state (avoids stale BB percepts).
     */
    @OPERATION
    public void read_hall_levels(
        OpFeedbackParam<Integer> outV1,
        OpFeedbackParam<Integer> outV2,
        OpFeedbackParam<Integer> outP,
        OpFeedbackParam<Integer> outC
    ) {
        outV1.set(v1Vel);
        outV2.set(v2Vel);
        outP.set(pianoVel);
        outC.set(celloVel);
    }

    /**
     * Resolves Moise+ compensate_failure mapping strictly from silent agents observed in AcousticSpaceArtifact
     * minus agents that signaled stigmergic readiness via readyCsv ([ORG-05], [MUS-04]).
     */
    @OPERATION
    public void compute_compensation_plan(
        int measure,
        int v1,
        int v2,
        int p,
        int c,
        String readyCsv,
        OpFeedbackParam<String> outCompPlan,
        OpFeedbackParam<Integer> outSilentCount,
        OpFeedbackParam<String> outSilentCsv
    ) {
        Set<String> ready = new HashSet<>();
        if (readyCsv != null && !readyCsv.isBlank()) {
            for (String item : readyCsv.split(",")) {
                if (!item.isBlank()) ready.add(item.trim());
            }
        }

        Set<String> silent = new LinkedHashSet<>();
        if (measure > 1) {
            if (v1 == 0 && !ready.contains("violin_1")) silent.add("violin_1");
            if (v2 == 0 && !ready.contains("violin_2")) silent.add("violin_2");
            if (p == 0  && !ready.contains("piano"))    silent.add("piano");
            if (c == 0  && !ready.contains("cello"))    silent.add("cello");
        }

        Set<String> healthy = new HashSet<>(Arrays.asList("violin_1", "violin_2", "piano", "cello"));
        healthy.removeAll(silent);

        List<String> pairs = new ArrayList<>();
        // Ensemble Minimum Quorum = 2 ([SYNC-06 / 9-A]): if < 2 healthy, leave plan empty -> Maestro HOLD
        if (healthy.size() >= 2) {
            for (String missing : silent) {
                String[] candidates = COMP_PRIORITY.getOrDefault(missing, new String[0]);
                for (String cand : candidates) {
                    if (healthy.contains(cand)) {
                        pairs.add(missing + "=" + cand);
                        break;
                    }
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
     * Pure in-memory (<0.1 ms, zero network lock!) recording of an agent's published velocity in AcousticSpaceArtifact.
     * HTTP submission runs concurrently outside this artifact via orchestra.submit_decision ([JCM-08]).
     */
    @OPERATION
    public void record_agent_level(int measure, String agentId, int avgVel) {
        if ("violin_1".equals(agentId)) v1Vel = avgVel;
        else if ("violin_2".equals(agentId)) v2Vel = avgVel;
        else if ("piano".equals(agentId)) pianoVel = avgVel;
        else if ("cello".equals(agentId)) celloVel = avgVel;

        getObsProperty("acoustic_levels").updateValues(measure, v1Vel, v2Vel, pianoVel, celloVel);
    }
}
