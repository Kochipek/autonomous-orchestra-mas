package orchestra;

import jason.asSemantics.DefaultInternalAction;
import jason.asSemantics.Intention;
import jason.asSemantics.TransitionSystem;
import jason.asSemantics.Unifier;
import jason.asSyntax.NumberTerm;
import jason.asSyntax.NumberTermImpl;
import jason.asSyntax.StringTerm;
import jason.asSyntax.StringTermImpl;
import jason.asSyntax.Term;
import orchestra.env.BridgeHttp;

import java.util.Map;

/**
 * Non-blocking Jason Internal Action: orchestra.consult_llm(...)
 * Suspends the calling agent's intention and dispatches HttpClient.sendAsync() so Jason reasoning
 * threads and CArtAgO artifact monitors are NEVER blocked while waiting for Ollama/LLM ([JCM-08]).
 */
public class consult_llm extends DefaultInternalAction {

    @Override
    public boolean suspendIntention() {
        return true;
    }

    @Override
    public Object execute(TransitionSystem ts, Unifier un, Term[] args) throws Exception {
        String bridgeUrl   = strip(args[0]);
        String agentId     = strip(args[1]);
        String role        = strip(args[2]);
        int measure        = asInt(args[3], 1);
        String mood        = strip(args[4]);
        String directive   = strip(args[5]);
        String harmony     = strip(args[6]);
        int v1             = asInt(args[7], 0);
        int v2             = asInt(args[8], 0);
        int p              = asInt(args[9], 0);
        int c              = asInt(args[10], 0);
        boolean canOrn     = "true".equalsIgnoreCase(strip(args[11]));
        String compTargets = strip(args[12]);
        double deadlineMs  = asDouble(args[13], 2500.0);

        long t0 = System.nanoTime();
        String json = "{"
            + "\"agent\":\"" + BridgeHttp.esc(agentId) + "\""
            + ",\"role\":\"" + BridgeHttp.esc(role) + "\""
            + ",\"measure\":" + measure
            + ",\"mood\":\"" + BridgeHttp.esc(mood) + "\""
            + ",\"directive\":\"" + BridgeHttp.esc(directive) + "\""
            + ",\"harmonic_context\":\"" + BridgeHttp.esc(harmony) + "\""
            + ",\"acoustic_feedback\":{\"violin_1\":" + v1 + ",\"violin_2\":" + v2 + ",\"piano\":" + p + ",\"cello\":" + c + "}"
            + ",\"can_ornament\":" + (canOrn ? "true" : "false")
            + ",\"comp_targets\":\"" + BridgeHttp.esc(compTargets) + "\""
            + ",\"deadline_ms\":" + deadlineMs
            + "}";
        int timeoutSec = Math.max(2, (int) Math.ceil((deadlineMs + 500.0) / 1000.0));

        final Intention intention = ts.getC().getSelectedIntention();
        final String key = "consult_llm_" + agentId + "_" + measure + "_" + System.nanoTime();
        ts.getC().addPendingIntention(key, intention);

        BridgeHttp.postJsonAsync(bridgeUrl + "/api/jacamo/consult_llm", json, timeoutSec)
            .whenComplete((resp, err) -> {
                String velDelta = "+0";
                String articulation = "legato";
                int octaveShift = 0;
                String ornamentation = "none";
                String reasoning = "DeadlineGuard (Jason BDI): LLM timeout -> safe base score committed.";
                String source = "deadline_fallback";

                if (err == null && resp != null) {
                    try {
                        Map<String, String> data = BridgeHttp.parseFlatJson(resp);
                        velDelta      = data.getOrDefault("velocity_adjustment", "+0");
                        articulation  = data.getOrDefault("articulation", "legato");
                        octaveShift   = BridgeHttp.getInt(data, "octave_shift", 0);
                        ornamentation = data.getOrDefault("ornamentation", "none");
                        reasoning     = data.getOrDefault("reasoning", "Jason BDI + LLM interpretation applied.");
                        source        = data.getOrDefault("source", "jacamo_bdi");
                    } catch (Exception ignored) {
                        // keep fallback defaults
                    }
                }

                double llmMs = Math.round(((System.nanoTime() - t0) / 1_000_000.0) * 10.0) / 10.0;
                Intention pending = ts.getC().removePendingIntention(key);
                if (pending != null) {
                    Unifier curUn = pending.peek().getUnif();
                    curUn.unifies(args[14], new StringTermImpl(velDelta));
                    curUn.unifies(args[15], new StringTermImpl(articulation));
                    curUn.unifies(args[16], new NumberTermImpl(octaveShift));
                    curUn.unifies(args[17], new StringTermImpl(ornamentation));
                    curUn.unifies(args[18], new StringTermImpl(reasoning));
                    curUn.unifies(args[19], new StringTermImpl(source));
                    curUn.unifies(args[20], new NumberTermImpl(llmMs));
                    pending.peek().removeCurrentStep();
                    ts.getC().resumeIntention(pending, null);
                    ts.getAgArch().wake();
                }
            });

        return true;
    }

    private static int asInt(Term t, int fallback) {
        if (t == null) {
            return fallback;
        }
        try {
            if (t instanceof NumberTerm) {
                return (int) Math.round(((NumberTerm) t).solve());
            }
            return Integer.parseInt(strip(t).trim());
        } catch (Exception ignored) {
            return fallback;
        }
    }

    private static double asDouble(Term t, double fallback) {
        if (t == null) {
            return fallback;
        }
        try {
            if (t instanceof NumberTerm) {
                return ((NumberTerm) t).solve();
            }
            return Double.parseDouble(strip(t).trim());
        } catch (Exception ignored) {
            return fallback;
        }
    }

    private static String strip(Term t) {
        if (t == null) {
            return "";
        }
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
