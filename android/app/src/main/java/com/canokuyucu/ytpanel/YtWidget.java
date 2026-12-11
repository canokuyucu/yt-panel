package com.canokuyucu.ytpanel;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.widget.RemoteViews;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

public class YtWidget extends AppWidgetProvider {
    public static final String ACTION_REFRESH = "com.canokuyucu.ytpanel.REFRESH";
    static final String PREFS = "cfg";

    @Override
    public void onUpdate(Context ctx, AppWidgetManager mgr, int[] ids) {
        refreshAsync(ctx);
    }

    @Override
    public void onReceive(Context ctx, Intent intent) {
        super.onReceive(ctx, intent);
        if (ACTION_REFRESH.equals(intent.getAction())) refreshAsync(ctx);
    }

    private void refreshAsync(Context ctx) {
        final PendingResult pr = goAsync();
        final Context app = ctx.getApplicationContext();
        render(app, "Güncelleniyor…");
        new Thread(() -> {
            try {
                String err = refresh(app);
                render(app, err);
            } finally {
                pr.finish();
            }
        }).start();
    }

    /** Veriyi indirir ve önbelleğe yazar. Hata varsa mesajını döner, yoksa null. */
    static String refresh(Context ctx) {
        SharedPreferences p = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        String url = p.getString("url", ""), pw = p.getString("pw", "");
        if (url.isEmpty() || pw.isEmpty()) return "Ayarlamak için dokun";
        try {
            JSONObject data = Fetcher.decrypt(Fetcher.download(Fetcher.dataUrl(url)), pw);
            JSONObject sum = Fetcher.summarize(data);
            sum.put("checked", new SimpleDateFormat("HH:mm", Locale.US).format(new Date()));
            p.edit().putString("cache", sum.toString()).apply();
            return null;
        } catch (Exception e) {
            return "Hata: " + e.getMessage();
        }
    }

    static void render(Context ctx, String status) {
        SharedPreferences p = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget);
        int[][] ids = {
                {R.id.ch1_title, R.id.ch1_subs, R.id.ch1_line},
                {R.id.ch2_title, R.id.ch2_subs, R.id.ch2_line}};
        String st = status;
        try {
            String cache = p.getString("cache", null);
            if (cache != null) {
                JSONObject sum = new JSONObject(cache);
                JSONArray rows = sum.getJSONArray("rows");
                for (int i = 0; i < 2 && i < rows.length(); i++) {
                    JSONObject r = rows.getJSONObject(i);
                    v.setTextViewText(ids[i][0], r.optString("title"));
                    v.setTextViewText(ids[i][1], r.optString("subs"));
                    v.setTextViewText(ids[i][2], r.optString("line"));
                }
                if (st == null) st = "Veri: " + sum.optString("updated") + " · kontrol " + sum.optString("checked");
            }
        } catch (Exception ignored) { }
        v.setTextViewText(R.id.status, st == null ? "" : st);

        // Gövdeye dokununca web paneli (ayar yoksa uygulama) açılsın
        String url = p.getString("url", "");
        Intent open = url.isEmpty()
                ? new Intent(ctx, MainActivity.class)
                : new Intent(Intent.ACTION_VIEW, Uri.parse(url.replace("data.enc.json", "")));
        open.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        v.setOnClickPendingIntent(R.id.root, PendingIntent.getActivity(ctx, 0, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));

        Intent refresh = new Intent(ctx, YtWidget.class).setAction(ACTION_REFRESH);
        v.setOnClickPendingIntent(R.id.refresh, PendingIntent.getBroadcast(ctx, 1, refresh,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));

        AppWidgetManager.getInstance(ctx).updateAppWidget(new ComponentName(ctx, YtWidget.class), v);
    }
}
