package com.canokuyucu.ytpanel;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/** Basit ayar ekranı: panel adresi + şifre. */
public class MainActivity extends Activity {
    private TextView status;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        SharedPreferences p = getSharedPreferences(YtWidget.PREFS, Context.MODE_PRIVATE);
        int pad = (int) (20 * getResources().getDisplayMetrics().density);

        LinearLayout ll = new LinearLayout(this);
        ll.setOrientation(LinearLayout.VERTICAL);
        ll.setPadding(pad, pad * 2, pad, pad);

        TextView h = new TextView(this);
        h.setText("Kanal Paneli – Widget ayarı");
        h.setTextSize(20);
        h.setTextColor(Color.WHITE);
        ll.addView(h);

        TextView info = new TextView(this);
        info.setText("\nPanel adresi (GitHub Pages) ve panel şifresini gir. Sonra ana ekrana uzun basıp Widget'lar > Kanal Paneli'ni ekle.\n");
        ll.addView(info);

        EditText url = new EditText(this);
        url.setHint("https://canokuyucu.github.io/yt-panel/");
        url.setInputType(InputType.TYPE_TEXT_VARIATION_URI);
        url.setText(p.getString("url", "https://canokuyucu.github.io/yt-panel/"));
        ll.addView(url, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        EditText pw = new EditText(this);
        pw.setHint("Panel şifresi");
        pw.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        pw.setText(p.getString("pw", ""));
        ll.addView(pw, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        Button save = new Button(this);
        save.setText("Kaydet ve dene");
        ll.addView(save);

        Button open = new Button(this);
        open.setText("Web panelini aç");
        ll.addView(open);

        status = new TextView(this);
        status.setPadding(0, pad, 0, 0);
        ll.addView(status);

        save.setOnClickListener(v -> {
            p.edit().putString("url", url.getText().toString().trim())
                    .putString("pw", pw.getText().toString()).apply();
            status.setText("Deneniyor…");
            final Context app = getApplicationContext();
            new Thread(() -> {
                String err = YtWidget.refresh(app);
                YtWidget.render(app, err);
                String msg = err == null ? "Tamam! Widget güncellendi.\n\n" + p.getString("cache", "") : err;
                runOnUiThread(() -> status.setText(msg));
            }).start();
        });
        open.setOnClickListener(v -> startActivity(new Intent(Intent.ACTION_VIEW,
                Uri.parse(url.getText().toString().trim()))));

        ScrollView sv = new ScrollView(this);
        sv.addView(ll);
        setContentView(sv);
    }
}
