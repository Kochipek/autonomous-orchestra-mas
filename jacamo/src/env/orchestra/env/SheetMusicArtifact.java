package orchestra.env;

import cartago.*;

/**
 * CArtAgO SheetMusicArtifact (Live JaCaMo 1.3.1 JVM — [JCM-06 / 1-A]).
 * External shared physical score for Pachelbel's Canon in D (16-measure cycle, 4-bar chord ostinato).
 * Allows any BDI MusicianAgent to inspect measure harmony, Cadenza windows, and silent peers' part metadata
 * during autonomous Moise+ compensate_failure recovery.
 */
public class SheetMusicArtifact extends Artifact {

    private static final String[] HARMONY_4BAR = {
        "D Major (I) -> A Major (V)",
        "B Minor (vi) -> F# Minor (iii)",
        "G Major (IV) -> D Major (I)",
        "G Major (IV) -> A Major (V)"
    };

    private String pieceName = "Pachelbel - Canon in D";

    @OPERATION
    public void init(String name) {
        if (name != null && !name.isBlank()) {
            this.pieceName = name;
        }
        defineObsProperty("piece_name", this.pieceName);
        defineObsProperty("key_signature", "D Major");
        defineObsProperty("time_signature", "4/4");
        defineObsProperty("cycle_length", 16);
        System.out.println("[JaCaMo CArtAgO] SheetMusicArtifact initialized -> " + this.pieceName);
    }

    @OPERATION
    public void query_measure_info(
        int measure,
        OpFeedbackParam<Integer> outCycleMeasure,
        OpFeedbackParam<String> outHarmonicContext,
        OpFeedbackParam<String> outIsCadenza
    ) {
        int safeM = Math.max(1, measure);
        int cm = ((safeM - 1) % 16) + 1;
        int bar4 = (safeM - 1) % 4;
        boolean cadenza = (cm == 15 || cm == 16);

        outCycleMeasure.set(cm);
        outHarmonicContext.set(HARMONY_4BAR[bar4]);
        outIsCadenza.set(cadenza ? "true" : "false");
    }

    @OPERATION
    public void query_part_meta(
        String targetAgent,
        int measure,
        OpFeedbackParam<String> outVoiceRole,
        OpFeedbackParam<Integer> outNoteCount
    ) {
        int cm = ((Math.max(1, measure) - 1) % 16) + 1;
        switch (targetAgent) {
            case "violin_1":
                outVoiceRole.set("lead_melody");
                outNoteCount.set(cm <= 4 ? 2 : (cm <= 8 ? 4 : (cm <= 12 ? 8 : (cm <= 14 ? 6 : 4))));
                break;
            case "violin_2":
                outVoiceRole.set("canon_counterpoint");
                outNoteCount.set(measure <= 4 ? 2 : 4);
                break;
            case "piano":
                outVoiceRole.set("baroque_arpeggio_harmony");
                outNoteCount.set(10);
                break;
            case "cello":
                outVoiceRole.set("ostinato_ground_bass");
                outNoteCount.set(2);
                break;
            default:
                outVoiceRole.set("ensemble");
                outNoteCount.set(0);
        }
    }
}
