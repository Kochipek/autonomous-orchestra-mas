package orchestra;

import jason.asSemantics.DefaultInternalAction;
import jason.asSemantics.Intention;
import jason.asSemantics.TransitionSystem;
import jason.asSemantics.Unifier;
import jason.asSyntax.NumberTerm;
import jason.asSyntax.NumberTermImpl;
import jason.asSyntax.StringTerm;
import jason.asSyntax.Term;
import orchestra.env.BridgeHttp;

import java.util.Map;

/**
 * Non-blocking Jason Internal Action: orchestra.submit_decision(...)
 * Submits a musician agent's BDI decision to FastAPI concurrently via HttpClient.sendAsync()
 * WITHOUT holding CArtAgO AcousticSpaceArtifact's monitor lock ([JCM-08]).
 */
public class submit_decision extends DefaultInternalAction {

    @Override
    public boolean suspendIntention() {
        return true;
    }

    @Override
    public Object execute(TransitionSystem ts, Unifier un, Term[] args) throws Exception {
        String bridgeUrl      = strip(args[0]);
        int seq               = (int) ((NumberTerm) args[1]).solve();
        String agentId        = strip(args[2]);
        String role           = strip(args[3]);
        int measure           = (int) ((NumberTerm) args[4]).solve();
        String velDelta       = strip(args[5]);
        String articulation   = strip(args[6]);
        int octaveShift       = (int) ((NumberTerm) args[7]).solve();
        String ornamentation  = strip(args[8]);
        String reasoning      = strip(args[9]);
        String source         = strip(args[10]);
        double llmMs          = ((NumberTerm) args[11]).solve();
        double totalMs        = ((NumberTerm) args[12]).solve();
        boolean isFaulted     = "true".equalsIgnoreCase(strip(args[13]));
        String compTargetsCsv = strip(args[14]);
        String compStrategy   = strip(args[15]);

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
            + ",\"faulted\":" + (isFaulted ? "true" : "false")
            + ",\"comp_targets\":\"" + BridgeHttp.esc(compTargetsCsv) + "\""
            + ",\"comp_strategy\":\"" + BridgeHttp.esc(compStrategy) + "\""
            + "}";

        final Intention intention = ts.getC().getSelectedIntention();
        final String key = "submit_dec_" + agentId + "_" + seq + "_" + System.nanoTime();
        ts.getC().addPendingIntention(key, intention);

        BridgeHttp.postJsonAsync(bridgeUrl + "/api/jacamo/musician_decision", json, 4)
            .whenComplete((resp, err) -> {
                int avgVel = isFaulted ? 0 : 72;
                if (err == null && resp != null) {
                    try {
                        Map<String, String> data = BridgeHttp.parseFlatJson(resp);
                        avgVel = BridgeHttp.getInt(data, "avg_velocity", avgVel);
                    } catch (Exception ignored) {
                        // keep default
                    }
                } else if (err != null) {
                    System.err.println("[JaCaMo] Failed posting musician_decision for " + agentId + ": " + err.getMessage());
                }

                Intention pending = ts.getC().removePendingIntention(key);
                if (pending != null) {
                    Unifier curUn = pending.peek().getUnif();
                    curUn.unifies(args[16], new NumberTermImpl(avgVel));
                    pending.peek().removeCurrentStep();
                    ts.getC().resumeIntention(pending, null);
                    ts.getAgArch().wake();
                }
            });

        return true;
    }

    private static String strip(Term t) {
        if (t instanceof StringTerm) {
            return ((StringTerm) t).getString();
        }
        String s = t.toString();
        if (s.length() >= 2 && s.startsWith("\"") && s.endsWith("\"")) {
            return s.substring(1, s.length() - 1);
        }
        return s;
    }
}
