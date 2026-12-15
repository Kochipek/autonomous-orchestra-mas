package orchestra.env;

import cartago.*;
import java.util.Map;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;

/**
 * CArtAgO MetronomeArtifact (Live JaCaMo 1.3.1 JVM).
 * Connects to Python FastAPI via long-polling (/api/jacamo/wait_tick) with boot_id restart detection
 * and publishes real CArtAgO Observable Properties (tick/10) to wake up Jason BDI agents on every Look-Ahead measure.
 */
public class MetronomeArtifact extends Artifact {

    private String bridgeUrl = "http://127.0.0.1:8000";
    private volatile long lastSeq = 0;
    private volatile String lastBootId = "";
    private volatile boolean alive = true;
    private ScheduledExecutorService hbExec;

    @OPERATION
    public void init(String url) {
        if (url != null && !url.isBlank()) {
            this.bridgeUrl = url;
        }
        defineObsProperty("bridge_url", this.bridgeUrl);
        defineObsProperty("current_bpm", 72.0);
        // tick(Seq, Measure, Bpm, BaseBpm, DeadlineMs, HarmonicContext, IsCadenza, ForcedDirective, FaultedCsv, ReadyCsv)
        defineObsProperty("tick", 0, 0, 72.0, 72.0, 3000.0, "D Major (I) -> A Major (V)", "false", "none", "", "");

        startHeartbeatThread();
        startTickListenerThread();
        System.out.println("[JaCaMo CArtAgO] MetronomeArtifact initialized -> bridge: " + this.bridgeUrl);
    }

    @OPERATION
    public void set_tempo(double newBpm) {
        double clamped = Math.round(Math.max(44.0, Math.min(140.0, newBpm)) * 10.0) / 10.0;
        getObsProperty("current_bpm").updateValue(clamped);
    }

    @INTERNAL_OPERATION
    void publish_tick(
        int seq,
        int measure,
        double bpm,
        double baseBpm,
        double deadlineMs,
        String harmonicContext,
        String isCadenza,
        String forcedDirective,
        String faultedCsv,
        String readyCsv
    ) {
        getObsProperty("current_bpm").updateValue(bpm);
        getObsProperty("tick").updateValues(
            seq, measure, bpm, baseBpm, deadlineMs, harmonicContext, isCadenza, forcedDirective, faultedCsv, readyCsv
        );
    }

    private void startHeartbeatThread() {
        hbExec = Executors.newSingleThreadScheduledExecutor(r -> {
            Thread t = new Thread(r, "jacamo-heartbeat");
            t.setDaemon(true);
            return t;
        });
        hbExec.scheduleAtFixedRate(() -> {
            if (!alive) return;
            try {
                String body = "{\"engine\":\"JaCaMo 1.3.1 JVM\",\"agents\":5,\"artifacts\":3,\"moise\":\"orchestra-os.xml\"}";
                BridgeHttp.postJson(bridgeUrl + "/api/jacamo/heartbeat", body, 3);
            } catch (Exception ignored) {
                // FastAPI might be restarting; keep retrying silently
            }
        }, 0, 2, TimeUnit.SECONDS);
    }

    private void startTickListenerThread() {
        Thread listener = new Thread(() -> {
            while (alive) {
                try {
                    String url = bridgeUrl + "/api/jacamo/wait_tick?last_seq=" + lastSeq + "&boot_id=" + lastBootId;
                    String resp = BridgeHttp.get(url, 15);
                    Map<String, String> data = BridgeHttp.parseFlatJson(resp);

                    // Detect FastAPI server restart via boot_id change -> reset lastSeq cleanly ([JCM-02])
                    String bootId = data.getOrDefault("boot_id", "");
                    if (!bootId.isEmpty() && !bootId.equals(lastBootId)) {
                        if (!lastBootId.isEmpty()) {
                            System.out.println("[JaCaMo CArtAgO] FastAPI restart detected (boot_id=" + bootId + ") -> resetting lastSeq=0");
                        }
                        lastBootId = bootId;
                        lastSeq = 0;
                    }

                    int seq = BridgeHttp.getInt(data, "seq", 0);
                    boolean idle = BridgeHttp.getBool(data, "idle", false);
                    if (!idle && seq > lastSeq) {
                        lastSeq = seq;
                        int measure = BridgeHttp.getInt(data, "measure", 1);
                        double bpm = BridgeHttp.getDouble(data, "bpm", 72.0);
                        double baseBpm = BridgeHttp.getDouble(data, "base_bpm", 72.0);
                        double deadlineMs = BridgeHttp.getDouble(data, "deadline_ms", 2800.0);
                        String harmony = data.getOrDefault("harmonic_context", "D Major (I) -> A Major (V)");
                        String isCadenza = BridgeHttp.getBool(data, "is_cadenza", false) ? "true" : "false";
                        String forcedDir = data.getOrDefault("forced_directive", "none");
                        if (forcedDir.isEmpty() || "null".equals(forcedDir)) forcedDir = "none";
                        String faultedCsv = data.getOrDefault("faulted_csv", "");
                        String readyCsv = data.getOrDefault("ready_csv", "");

                        execInternalOp(
                            "publish_tick",
                            seq, measure, bpm, baseBpm, deadlineMs, harmony, isCadenza, forcedDir, faultedCsv, readyCsv
                        );
                    }
                } catch (Exception e) {
                    try {
                        Thread.sleep(600);
                    } catch (InterruptedException ie) {
                        break;
                    }
                }
            }
        }, "jacamo-tick-listener");
        listener.setDaemon(true);
        listener.start();
    }
}
