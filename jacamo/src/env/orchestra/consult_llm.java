package orchestra;

import jason.asSemantics.DefaultInternalAction;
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
 * Custom Jason Internal Action: orchestra.consult_llm(...)
 * Runs concurrently per agent thread (without blocking CArtAgO artifact monitors!),
 * consulting Python's LLMInterpreter service with DeadlineGuard protection.
 *
 * Usage in AgentSpeak (.asl):
 *   orchestra.consult_llm(
 *     BridgeUrl, AgentId, Role, Measure, Mood, Directive, HarmonicContext,
 *     V1, V2, Piano, Cello, CanOrnament, CompTargetsCsv, DeadlineMs,
 *     VelDelta, Articulation, OctaveShift, Ornamentation, Reasoning, Source, LlmMs
 *   )
 */
public class consult_llm extends DefaultInternalAction {

    @Override
    public Object execute(TransitionSystem ts, Unifier un, Term[] args) throws Exception {
        String bridgeUrl   = strip(args[0]);
        String agentId     = strip(args[1]);
        String role        = strip(args[2]);
        int measure        = (int) ((NumberTerm) args[3]).solve();
        String mood        = strip(args[4]);
        String directive   = strip(args[5]);
        String harmony     = strip(args[6]);
        int v1             = (int) ((NumberTerm) args[7]).solve();
        int v2             = (int) ((NumberTerm) args[8]).solve();
        int p              = (int) ((NumberTerm) args[9]).solve();
        int c              = (int) ((NumberTerm) args[10]).solve();
        boolean canOrn     = "true".equalsIgnoreCase(strip(args[11]));
        String compTargets = strip(args[12]);
        double deadlineMs  = ((NumberTerm) args[13]).solve();

        long t0 = System.nanoTime();
        String velDelta = "+0";
        String articulation = "legato";
        int octaveShift = 0;
        String ornamentation = "none";
        String reasoning = "Jason BDI fallback interpretation.";
        String source = "jacamo_deadline_fallback";

        try {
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
            String resp = BridgeHttp.postJson(bridgeUrl + "/api/jacamo/consult_llm", json, timeoutSec);
            Map<String, String> data = BridgeHttp.parseFlatJson(resp);

            velDelta      = data.getOrDefault("velocity_adjustment", "+0");
            articulation  = data.getOrDefault("articulation", "legato");
            octaveShift   = BridgeHttp.getInt(data, "octave_shift", 0);
            ornamentation = data.getOrDefault("ornamentation", "none");
            reasoning     = data.getOrDefault("reasoning", "Jason BDI + LLM interpretation applied.");
            source        = data.getOrDefault("source", "jacamo_bdi");
        } catch (Exception e) {
            reasoning = "DeadlineGuard (Jason BDI): LLM timeout -> safe base score committed.";
            source = "deadline_fallback";
        }

        double llmMs = Math.round(((System.nanoTime() - t0) / 1_000_000.0) * 10.0) / 10.0;

        return un.unifies(args[14], new StringTermImpl(velDelta))
            && un.unifies(args[15], new StringTermImpl(articulation))
            && un.unifies(args[16], new NumberTermImpl(octaveShift))
            && un.unifies(args[17], new StringTermImpl(ornamentation))
            && un.unifies(args[18], new StringTermImpl(reasoning))
            && un.unifies(args[19], new StringTermImpl(source))
            && un.unifies(args[20], new NumberTermImpl(llmMs));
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
