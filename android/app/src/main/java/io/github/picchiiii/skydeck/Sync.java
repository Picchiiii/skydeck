package io.github.picchiiii.skydeck;

import java.io.IOException;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Copies the pages, the logbook and the recordings to the phone. */
final class Sync {
    /** Answers that are stored whenever they pass by, and shown while the PC is off. */
    static final Pattern KEPT = Pattern.compile("/api/(logbook|career|settings|plan|routes|roster|briefing|connect|flights/[^/?]+(/recording)?)");
    private static final String[] ALWAYS = {"logbook", "career", "settings", "plan", "routes", "roster", "connect", "controls", "checklist"};
    private static final Pattern FILE = Pattern.compile("^\\s*\"(/[^\"]*)\",?\\s*$", Pattern.MULTILINE);

    private Sync() {}

    /**
     * Bring the store up to date.
     *
     * @param recordings Whether to fetch replays too, which can be large on mobile data.
     */
    static void run(String base, String version, Store store, boolean recordings) throws IOException, JSONException {
        Store.Entry stored = store.get("version");
        if (stored == null || !version.equals(new String(stored.body()))) pages(base, version, store);
        for (String name : ALWAYS) keep(base, "/api/" + name, store);

        JSONArray flights = new JSONObject(new String(store.get("/api/logbook").body())).getJSONArray("flights");
        // The newest flight may still go on. Its copy is fetched again until a later look finds it over.
        Store.Entry partial = store.get("partial");
        String again = partial == null ? "" : new String(partial.body());
        for (int i = 0; i < flights.length(); i++) {
            JSONObject flight = flights.getJSONObject(i);
            String id = flight.getString("id"), path = "/api/flights/" + id;
            boolean changing = i == 0 && !flight.getBoolean("complete");
            boolean renew = changing || id.equals(again);
            if (renew || !store.has(path)) keep(base, path, store);
            if (recordings && flight.getBoolean("recorded") && (renew || !store.has(path + "/recording"))) keep(base, path + "/recording", store);
            if (changing) store.put("partial", "text/plain", id.getBytes());
            else if (renew && recordings) store.put("partial", "text/plain", new byte[0]);
        }
    }

    /** All files of one version are fetched before any is stored, so versions never mix. */
    private static void pages(String base, String version, Store store) throws IOException {
        Map<String, Pc.Answer> files = new LinkedHashMap<>();
        Matcher list = FILE.matcher(fetch(base, "/sw.js").text());
        while (list.find()) files.put(list.group(1), fetch(base, list.group(1)));
        for (Map.Entry<String, Pc.Answer> file : files.entrySet()) store.put(file.getKey(), file.getValue().type(), file.getValue().body());
        store.put("version", "text/plain", version.getBytes());
    }

    private static void keep(String base, String path, Store store) throws IOException {
        Pc.Answer answer = fetch(base, path);
        store.put(path, answer.type(), answer.body());
    }

    private static Pc.Answer fetch(String base, String path) throws IOException {
        Pc.Answer answer = Pc.get(base + path, 5000, 30000);
        if (answer.code() != 200) throw new IOException(path + ": " + answer.code());
        return answer;
    }
}
