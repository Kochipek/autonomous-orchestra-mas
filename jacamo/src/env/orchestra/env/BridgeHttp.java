package orchestra.env;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.HashMap;
import java.util.Map;

/**
 * Lightweight zero-dependency HTTP & flat-JSON helper for Java 21 CArtAgO Artifacts
 * and Jason Internal Actions communicating with the Python FastAPI Audio/LLM Bridge.
 */
public final class BridgeHttp {

    private static final HttpClient CLIENT = HttpClient.newBuilder()
        .connectTimeout(Duration.ofSeconds(3))
        .build();

    private BridgeHttp() {}

    public static String get(String url, int timeoutSec) throws Exception {
        HttpRequest req = HttpRequest.newBuilder()
            .uri(URI.create(url))
            .timeout(Duration.ofSeconds(timeoutSec))
            .GET()
            .build();
        HttpResponse<String> resp = CLIENT.send(req, HttpResponse.BodyHandlers.ofString());
        if (resp.statusCode() >= 400) {
            throw new RuntimeException("HTTP GET " + resp.statusCode() + " from " + url);
        }
        return resp.body();
    }

    public static String postJson(String url, String jsonBody, int timeoutSec) throws Exception {
        HttpRequest req = HttpRequest.newBuilder()
            .uri(URI.create(url))
            .timeout(Duration.ofSeconds(timeoutSec))
            .header("Content-Type", "application/json; charset=utf-8")
            .POST(HttpRequest.BodyPublishers.ofString(jsonBody))
            .build();
        HttpResponse<String> resp = CLIENT.send(req, HttpResponse.BodyHandlers.ofString());
        if (resp.statusCode() >= 400) {
            throw new RuntimeException("HTTP POST " + resp.statusCode() + " from " + url + ": " + resp.body());
        }
        return resp.body();
    }

    public static String esc(String s) {
        if (s == null) return "";
        StringBuilder sb = new StringBuilder(s.length() + 8);
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            switch (c) {
                case '\\': sb.append("\\\\"); break;
                case '"':  sb.append("\\\""); break;
                case '\n': sb.append("\\n");  break;
                case '\r': sb.append("\\r");  break;
                case '\t': sb.append("\\t");  break;
                default:   sb.append(c);
            }
        }
        return sb.toString();
    }

    /**
     * Parses a flat JSON object {"k": "v", "n": 123, "b": true} into a String map.
     */
    public static Map<String, String> parseFlatJson(String json) {
        Map<String, String> map = new HashMap<>();
        if (json == null) return map;
        String s = json.trim();
        if (s.length() < 2 || s.charAt(0) != '{') return map;

        int i = 1;
        int len = s.length() - 1;
        while (i < len) {
            while (i < len && (Character.isWhitespace(s.charAt(i)) || s.charAt(i) == ',')) i++;
            if (i >= len || s.charAt(i) != '"') break;
            int[] nextIdx = new int[1];
            String key = readJsonString(s, i, nextIdx);
            i = nextIdx[0];

            while (i < len && (Character.isWhitespace(s.charAt(i)) || s.charAt(i) == ':')) i++;
            if (i >= len) break;

            String val;
            if (s.charAt(i) == '"') {
                val = readJsonString(s, i, nextIdx);
                i = nextIdx[0];
            } else {
                int start = i;
                while (i < len && s.charAt(i) != ',' && s.charAt(i) != '}') i++;
                val = s.substring(start, i).trim();
            }
            map.put(key, val);
        }
        return map;
    }

    private static String readJsonString(String s, int startQuote, int[] nextOut) {
        StringBuilder sb = new StringBuilder();
        int i = startQuote + 1;
        while (i < s.length()) {
            char c = s.charAt(i);
            if (c == '\\' && i + 1 < s.length()) {
                char n = s.charAt(i + 1);
                switch (n) {
                    case '"':  sb.append('"');  break;
                    case '\\': sb.append('\\'); break;
                    case 'n':  sb.append('\n'); break;
                    case 'r':  sb.append('\r'); break;
                    case 't':  sb.append('\t'); break;
                    default:   sb.append(n);    break;
                }
                i += 2;
            } else if (c == '"') {
                nextOut[0] = i + 1;
                return sb.toString();
            } else {
                sb.append(c);
                i++;
            }
        }
        nextOut[0] = i;
        return sb.toString();
    }

    public static int getInt(Map<String, String> m, String k, int def) {
        try {
            String v = m.get(k);
            if (v == null || v.isEmpty() || "null".equals(v)) return def;
            return (int) Math.round(Double.parseDouble(v));
        } catch (Exception e) {
            return def;
        }
    }

    public static double getDouble(Map<String, String> m, String k, double def) {
        try {
            String v = m.get(k);
            if (v == null || v.isEmpty() || "null".equals(v)) return def;
            return Double.parseDouble(v);
        } catch (Exception e) {
            return def;
        }
    }

    public static boolean getBool(Map<String, String> m, String k, boolean def) {
        String v = m.get(k);
        if (v == null) return def;
        return "true".equalsIgnoreCase(v);
    }
}
