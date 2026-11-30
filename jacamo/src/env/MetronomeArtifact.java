package orchestra.env;

import cartago.*;

/**
 * MetronomeArtifact — Orkestranın zamansal kalbi.
 * Look-Ahead Measure Buffering için N+1 ölçüsünün hesaplama penceresini açar.
 */
public class MetronomeArtifact extends Artifact {

    private int currentMeasure = 0;
    private int currentBpm = 72;

    void init(int initialBpm) {
        this.currentBpm = initialBpm;
        defineObsProperty("tick", 0, initialBpm);
        defineObsProperty("current_bpm", initialBpm);
    }

    @OPERATION
    void advanceMeasure() {
        currentMeasure++;
        getObsProperty("tick").updateValues(currentMeasure, currentBpm);
    }

    @OPERATION
    void set_tempo(int newBpm) {
        this.currentBpm = Math.max(40, Math.min(160, newBpm));
        getObsProperty("current_bpm").updateValue(this.currentBpm);
    }
}
