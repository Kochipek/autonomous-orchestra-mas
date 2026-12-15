package orchestra.env;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.CompletableFuture;

/**
 * Lightweight zero-dependency HTTP & resilient JSON helper for Java 21 CArtAgO Artifacts
 * and Jason Internal Actions communicating with the Python FastAPI Audio/LLM Bridge.
 * Supports both synchronous calls and non-blocking CompletableFuture sendAsync() calls,
 * plus full Unicode escape (backslash-uXXXX) decoding and nested object/array skipping.
 */
public final class BridgeHttp {

    private static final HttpClient CLIENT = HttpClient.newBuilder()
        .version(HttpClient.Version.HTTP_1_1)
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

    public static CompletableFuture<String> postJsonAsync(String url, String jsonBody, int timeoutSec) {
        HttpRequest req = HttpRequest.newBuilder()
            .uri(URI.create(url))
            .timeout(Duration.ofSeconds(timeoutSec))
            .header("Content-Type", "application/json; charset=utf-8")
            .POST(HttpRequest.BodyPublishers.ofString(jsonBody))
            .build();
        return CLIENT.sendAsync(req, HttpResponse.BodyHandlers.ofString())
            .thenApply(resp -> {
                if (resp.statusCode() >= 400) {
                    throw new RuntimeException("HTTP POST " + resp.statusCode() + " from " + url + ": " + resp.body());
                }
                return resp.body();
            });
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
                default:
                    if (c < 0x20) {
                        sb.append(String.format("\\u%04x", (int) c));
                    } else {
                        sb.append(c);
                    }
            }
        }
        return sb.toString();
    }

    /**
     * Parses top-level keys of a JSON object into a String map.
     * Safely decodes Unicode escapes (backslash-uXXXX) and captures/skips nested {...} objects or [...] arrays
     * without corrupting subsequent sibling fields.
     */
    public static Map<String, String> parseFlatJson(String json) {
        Map<String, String> map = new HashMap<>();
        if (json == null) return map;
        String s = json.trim();
        if (s.length() < 2 || s.charAt(0) != '{') return map;

        int i = 1;
        int len = s.length() - 1;
        int[] nextIdx = new int[1];

        while (i < len) {
            while (i < len && (Character.isWhitespace(s.charAt(i)) || s.charAt(i) == ',')) i++;
            if (i >= len || s.charAt(i) != '"') break;
            String key = readJsonString(s, i, nextIdx);
            i = nextIdx[0];

            while (i < len && (Character.isWhitespace(s.charAt(i)) || s.charAt(i) == ':')) i++;
            if (i >= len) break;

            char ch = s.charAt(i);
            String val;
            if (ch == '"') {
                val = readJsonString(s, i, nextIdx);
                i = nextIdx[0];
            } else if (ch == '{' || ch == '[') {
                val = readNestedComposite(s, i, nextIdx);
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

    private static String readNestedComposite(String s, int startIdx, int[] nextOut) {
        char open = s.charAt(startIdx);
        char close = (open == '{') ? '}' : ']';
        int depth = 0;
        boolean inStr = false;
        int i = startIdx;
        while (i < s.length()) {
            char c = s.charAt(i);
            if (inStr) {
                if (c == '\\' && i + 1 < s.length()) {
                    i += 2;
                    continue;
                }
                if (c == '"') inStr = false;
            } else {
                if (c == '"') {
                    inStr = true;
                } else if (c == open) {
                    depth++;
                } else if (c == close) {
                    depth--;
                    if (depth == 0) {
                        nextOut[0] = i + 1;
                        return s.substring(startIdx, i + 1);
                    }
                }
            }
            i++;
        }
        nextOut[0] = i;
        return s.substring(startIdx);
    }

    private static String readJsonString(String s, int startQuote, int[] nextOut) {
        StringBuilder sb = new StringBuilder();
        int i = startQuote + 1;
        while (i < s.length()) {
            char c = s.charAt(i);
            if (c == '\\' && i + 1 < s.length()) {
                char n = s.charAt(i + 1);
                switch (n) {
                    case '"':  sb.append('"');  i += 2; break;
                    case '\\': sb.append('\\'); i += 2; break;
                    case '/':  sb.append('/');  i += 2; break;
                    case 'b':  sb.append('\b'); i += 2; break;
                    case 'f':  sb.append('\f'); i += 2; break;
                    case 'n':  sb.append('\n'); i += 2; break;
                    case 'r':  sb.append('\r'); i += 2; break;
                    case 't':  sb.append('\t'); i += 2; break;
                    case 'u':
                        if (i + 5 < s.length()) {
                            String hex = s.substring(i + 2, i + 6);
                            try {
                                sb.append((char) Integer.parseInt(hex, 16));
                                i += 6;
                                break;
                            } catch (NumberFormatException ignored) {
                                // fall through
                            }
                        }
                        sb.append('u');
                        i += 2;
                        break;
                    default:
                        sb.append(n);
                        i += 2;
                        break;
                }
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
