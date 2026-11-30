package orchestra.env;

import cartago.*;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * AcousticSpaceArtifact — Konser salonunun paylaşılan akustik hafızası.
 * Ajanlar diğer enstrümanların ses şiddetini ve sessizlik/arıza durumunu buradan algılar.
 */
public class AcousticSpaceArtifact extends Artifact {

    private final Map<String, Integer> lastVelocity = new ConcurrentHashMap<>();

    void init() {
        defineObsProperty("acoustic_summary", 0, 0, 0, 0, 0);
        defineObsProperty("conductor_mood", "serene");
    }

    @OPERATION
    void update_acoustic_space(String agentId, int measure, int avgVelocity) {
        lastVelocity.put(agentId, avgVelocity);
        getObsProperty("acoustic_summary").updateValues(
            measure,
            lastVelocity.getOrDefault("violin_1", 0),
            lastVelocity.getOrDefault("violin_2", 0),
            lastVelocity.getOrDefault("piano", 0),
            lastVelocity.getOrDefault("cello", 0)
        );
    }

    @OPERATION
    void publish_directive(int measure, String mood, String directiveText) {
        getObsProperty("conductor_mood").updateValue(mood);
        signal("directive_published", measure, mood, directiveText);
    }
}
