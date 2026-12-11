package com.canokuyucu.ytpanel;

import android.util.Base64;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.text.NumberFormat;
import java.util.Locale;

import javax.crypto.Cipher;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.PBEKeySpec;
import javax.crypto.spec.SecretKeySpec;

/** data.enc.json'u indirir, şifresini çözer ve widget için kısa özet üretir. */
public final class Fetcher {
    private Fetcher() {}

    public static String dataUrl(String base) {
        String b = base.trim();
        if (b.endsWith(".json")) return b;
        if (!b.endsWith("/")) b += "/";
        return b + "data.enc.json";
    }

    public static String download(String url) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(url + "?t=" + System.currentTimeMillis()).openConnection();
        c.setConnectTimeout(10000);
        c.setReadTimeout(15000);
        c.setUseCaches(false);
        if (c.getResponseCode() != 200) throw new Exception("HTTP " + c.getResponseCode());
        try (InputStream in = c.getInputStream()) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            return out.toString("UTF-8");
        } finally {
            c.disconnect();
        }
    }

    /** fetch.py ile aynı: PBKDF2-HMAC-SHA256 -> AES-256-GCM */
    public static JSONObject decrypt(String blobJson, String password) throws Exception {
        JSONObject b = new JSONObject(blobJson);
        byte[] salt = Base64.decode(b.getString("salt"), Base64.DEFAULT);
        byte[] iv = Base64.decode(b.getString("iv"), Base64.DEFAULT);
        byte[] ct = Base64.decode(b.getString("ct"), Base64.DEFAULT);
        int iter = b.optInt("iter", 150000);
        SecretKeyFactory f = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256");
        byte[] key = f.generateSecret(new PBEKeySpec(password.toCharArray(), salt, iter, 256)).getEncoded();
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, new SecretKeySpec(key, "AES"), new GCMParameterSpec(128, iv));
        byte[] pt;
        try {
            pt = cipher.doFinal(ct);
        } catch (Exception e) {
            throw new Exception("Şifre yanlış");
        }
        return new JSONObject(new String(pt, StandardCharsets.UTF_8));
    }

    /** Widget'ta gösterilecek özet: kanal başına başlık, abone, son 28 gün satırı. */
    public static JSONObject summarize(JSONObject data) throws Exception {
        JSONObject out = new JSONObject();
        out.put("updated", data.optString("updated"));
        JSONArray rows = new JSONArray();
        JSONArray chs = data.getJSONArray("channels");
        for (int i = 0; i < chs.length(); i++) {
            JSONObject ch = chs.getJSONObject(i);
            JSONObject r = new JSONObject();
            if (!ch.has("channel")) {
                r.put("title", "Hata");
                r.put("subs", "");
                r.put("line", ch.optString("error", "çekilemedi"));
                rows.put(r);
                continue;
            }
            JSONObject info = ch.getJSONObject("channel");
            JSONArray daily = ch.optJSONArray("daily");
            long views = 0, net = 0;
            double rev = 0;
            boolean hasRev = false;
            if (daily != null) {
                for (int k = Math.max(0, daily.length() - 28); k < daily.length(); k++) {
                    JSONObject d = daily.getJSONObject(k);
                    views += d.optLong("views");
                    net += d.optLong("subscribersGained") - d.optLong("subscribersLost");
                    if (!d.isNull("estimatedRevenue") && d.has("estimatedRevenue")) {
                        hasRev = true;
                        rev += d.optDouble("estimatedRevenue", 0);
                    }
                }
            }
            StringBuilder line = new StringBuilder("28g: ").append(compact(views)).append(" izl · ")
                    .append(net >= 0 ? "+" : "").append(compact(net)).append(" abone");
            if (hasRev) line.append(String.format(Locale.US, " · $%.0f", rev));
            r.put("title", info.optString("title"));
            r.put("subs", NumberFormat.getIntegerInstance(new Locale("tr", "TR")).format(info.optLong("subscribers")));
            r.put("line", line.toString());
            rows.put(r);
        }
        out.put("rows", rows);
        return out;
    }

    static String compact(long n) {
        long a = Math.abs(n);
        if (a >= 1_000_000) return String.format(new Locale("tr", "TR"), "%.1f Mn", n / 1e6);
        if (a >= 10_000) return String.format(new Locale("tr", "TR"), "%.1f B", n / 1e3);
        return NumberFormat.getIntegerInstance(new Locale("tr", "TR")).format(n);
    }
}
