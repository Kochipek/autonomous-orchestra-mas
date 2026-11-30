package orchestra.env;

import cartago.*;
import java.util.Map;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;

/**
 * CArtAgO MetronomeArtifact (Live JaCaMo 1.3.1 JVM).
 * Connects to Python FastAPI via long-polling (/api/jacamo/wait_tick) and publishes
 * real CArtAgO Observable Properties (tick/9) to wake up Jason BDI agents on every Look-Ahead measure.
 */
public class MetronomeArtifact extends Artifact {

    private String bridgeUrl = "http://127.0.0.1:8000";
    private volatile long lastSeq = 0;
    private volatile boolean alive = true;
    private ScheduledExecutorService hbExec;

    @OPERATION
    public void init(String url) {
        if (url != null && !url.isBlank()) {
            this.bridgeUrl = url;
        }
        // Observable properties observed by MaestroAgent and all 4 MusicianAgents
        defineObsProperty("bridge_url", this.bridgeUrl);
        defineObsProperty("current_bpm", 72.0);
        // tick(Seq, Measure, Bpm, BaseBpm, DeadlineMs, HarmonicContext, IsCadenza, ForcedDirective, FaultedCsv)
        defineObsProperty("tick", 0, 0, 72.0, 72.0, 3000.0, "D Major (I) -> A Major (V)", "false", "none", "");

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
        String faultedCsv
    ) {
        getObsProperty("current_bpm").updateValue(bpm);
        getObsProperty("tick").updateValues(
            seq, measure, bpm, baseBpm, deadlineMs, harmonicContext, isCadenza, forcedDirective, faultedCsv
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
                String body = "{\"engine\":\"JaCaMo 1.3.1 JVM\",\"agents\":5,\"artifacts\":2,\"moise\":\"orchestra-os.xml\"}";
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
                    String resp = BridgeHttp.get(bridgeUrl + "/api/jacamo/wait_tick?last_seq=" + lastSeq, 15);
                    Map<String, String> data = BridgeHttp.parseFlatJson(resp);
                    int seq = BridgeHttp.getInt(data, "seq", 0);
                    if (seq > lastSeq) {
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

                        execInternalOp(
                            "publish_tick",
                            seq, measure, bpm, baseBpm, deadlineMs, harmony, isCadenza, forcedDir, faultedCsv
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
