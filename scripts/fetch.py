"""
YouTube Analiz Paneli - veri çekici.

GitHub Actions bu dosyayı birkaç saatte bir çalıştırır:
  1. Her kanalın refresh token'ı ile erişim token'ı alır
  2. YouTube Data API + YouTube Analytics API'den verileri çeker
  3. Hepsini tek bir JSON'da toplar, panel şifresiyle AES-256-GCM ile şifreler
  4. docs/data.enc.json olarak yazar (web paneli ve Android widget bunu okur)

Gerekli ortam değişkenleri (GitHub > Settings > Secrets and variables > Actions):
  GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET
  REFRESH_TOKEN_1, REFRESH_TOKEN_2   (her kanal için tools/get_token.py ile alınır)
  PANEL_PASSWORD                     (panel/widget açma şifresi)

Yerelde sahte veriyle denemek için:  python scripts/fetch.py --demo
"""
import base64
import datetime as dt
import json
import os
import random
import sys
import urllib.error
import urllib.parse
import urllib.request

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

PBKDF2_ITER = 150_000
OUT = os.path.join(os.path.dirname(__file__), "..", "docs", "data.enc.json")
DAYS = 90  # günlük grafik için geriye dönük gün sayısı


# ---------------------------------------------------------------- HTTP yardımcıları
def http_json(url, data=None, token=None):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = None
    if data is not None:
        body = urllib.parse.urlencode(data).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        msg = e.read().decode(errors="replace")
        raise RuntimeError(f"HTTP {e.code} {url.split('?')[0]}: {msg[:400]}") from None


def access_token(refresh_token):
    r = http_json(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": os.environ["GOOGLE_CLIENT_ID"],
            "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
    )
    return r["access_token"]


def yt(path, token, **params):
    url = f"https://www.googleapis.com/youtube/v3/{path}?" + urllib.parse.urlencode(params)
    return http_json(url, token=token)


def analytics(token, **params):
    params.setdefault("ids", "channel==MINE")
    url = "https://youtubeanalytics.googleapis.com/v2/reports?" + urllib.parse.urlencode(params)
    r = http_json(url, token=token)
    cols = [h["name"] for h in r.get("columnHeaders", [])]
    return [dict(zip(cols, row)) for row in r.get("rows", []) or []]


def try_analytics(warnings, label, token, **params):
    """Bir metrik grubu desteklenmezse (ör. gelir: kanal para kazanmıyorsa) paneli bozmadan atla."""
    try:
        return analytics(token, **params)
    except RuntimeError as e:
        warnings.append(f"{label}: {e}")
        return None


# ---------------------------------------------------------------- tek kanal
def fetch_channel(refresh_token):
    tok = access_token(refresh_token)
    warnings = []
    today = dt.date.today()
    end = today.isoformat()
    start = (today - dt.timedelta(days=DAYS)).isoformat()
    start28 = (today - dt.timedelta(days=28)).isoformat()

    ch = yt("channels", tok, part="snippet,statistics", mine="true")["items"][0]
    st = ch["statistics"]
    info = {
        "id": ch["id"],
        "title": ch["snippet"]["title"],
        "handle": ch["snippet"].get("customUrl", ""),
        "thumb": ch["snippet"]["thumbnails"].get("medium", ch["snippet"]["thumbnails"]["default"])["url"],
        "subscribers": int(st.get("subscriberCount", 0)),
        "views": int(st.get("viewCount", 0)),
        "videos": int(st.get("videoCount", 0)),
    }

    # Günlük ana metrikler
    daily = analytics(
        tok, startDate=start, endDate=end, dimensions="day", sort="day",
        metrics="views,estimatedMinutesWatched,averageViewDuration,subscribersGained,subscribersLost,likes,comments,shares",
    )
    # Gelir (sadece para kazanan kanallarda; yoksa atlanır)
    rev = try_analytics(
        warnings, "gelir", tok, startDate=start, endDate=end, dimensions="day", sort="day",
        metrics="estimatedRevenue",
    )
    rev_by_day = {r["day"]: r.get("estimatedRevenue", 0) for r in (rev or [])}
    for d in daily:
        d["estimatedRevenue"] = rev_by_day.get(d["day"]) if rev is not None else None

    # Son 28 günün en iyi videoları
    top = analytics(
        tok, startDate=start28, endDate=end, dimensions="video", sort="-views", maxResults=10,
        metrics="views,estimatedMinutesWatched,averageViewPercentage,subscribersGained,likes",
    )
    if top:
        ids = ",".join(t["video"] for t in top)
        vids = {v["id"]: v for v in yt("videos", tok, part="snippet,contentDetails", id=ids).get("items", [])}
        for t in top:
            v = vids.get(t["video"], {})
            sn = v.get("snippet", {})
            t["title"] = sn.get("title", t["video"])
            t["thumb"] = sn.get("thumbnails", {}).get("medium", {}).get("url", "")
            t["published"] = sn.get("publishedAt", "")[:10]
            t["duration"] = v.get("contentDetails", {}).get("duration", "")

    # Trafik kaynakları ve ülkeler (son 28 gün)
    traffic = try_analytics(
        warnings, "trafik", tok, startDate=start28, endDate=end,
        dimensions="insightTrafficSourceType", metrics="views", sort="-views",
    ) or []
    countries = try_analytics(
        warnings, "ülkeler", tok, startDate=start28, endDate=end,
        dimensions="country", metrics="views", sort="-views", maxResults=8,
    ) or []

    # Son yüklenen 5 video (herkese açık sayılarla)
    recent = []
    search = yt("search", tok, part="id", forMine="true", type="video", order="date", maxResults=5)
    rids = ",".join(i["id"]["videoId"] for i in search.get("items", []))
    if rids:
        for v in yt("videos", tok, part="snippet,statistics", id=rids).get("items", []):
            recent.append({
                "id": v["id"],
                "title": v["snippet"]["title"],
                "thumb": v["snippet"]["thumbnails"].get("medium", {}).get("url", ""),
                "published": v["snippet"]["publishedAt"][:16].replace("T", " "),
                "views": int(v["statistics"].get("viewCount", 0)),
                "likes": int(v["statistics"].get("likeCount", 0)),
                "comments": int(v["statistics"].get("commentCount", 0)),
            })

    return {
        "channel": info, "daily": daily, "top": top, "traffic": traffic,
        "countries": countries, "recent": recent, "warnings": warnings,
    }


# ---------------------------------------------------------------- demo verisi
def demo_channel(name, handle, base_subs, base_views, monetized):
    rnd = random.Random(name)
    today = dt.date.today()
    daily = []
    for i in range(DAYS, 0, -1):
        day = today - dt.timedelta(days=i)
        trend = 1 + (DAYS - i) / DAYS
        v = int(base_views * trend * rnd.uniform(0.6, 1.5))
        daily.append({
            "day": day.isoformat(), "views": v,
            "estimatedMinutesWatched": int(v * rnd.uniform(0.3, 0.8)),
            "averageViewDuration": rnd.randint(18, 45),
            "subscribersGained": int(v * rnd.uniform(0.004, 0.012)),
            "subscribersLost": int(v * rnd.uniform(0.0005, 0.002)),
            "likes": int(v * 0.03), "comments": int(v * 0.002), "shares": int(v * 0.004),
            "estimatedRevenue": round(v * rnd.uniform(0.0006, 0.0012), 2) if monetized else None,
        })
    titles = ["Tarihin en garip savaşı", "Bir gecede kaybolan köy", "Padişahın gizli mektubu",
              "Kimsenin bilmediği icat", "Denizin altındaki şehir", "Yanlış anlaşılan kahraman",
              "1000 yıllık bilmece", "Sultanın aşçısı", "Unutulan imparatorluk", "Çölde bulunan harita"]
    top = [{"video": f"v{k}", "title": t, "thumb": "", "published": "2026-11-%02d" % (k + 1),
            "duration": "PT45S", "views": int(base_views * 3 / (k + 1)),
            "estimatedMinutesWatched": int(base_views / (k + 1)), "averageViewPercentage": rnd.uniform(55, 98),
            "subscribersGained": int(base_views * 0.02 / (k + 1)), "likes": int(base_views * 0.08 / (k + 1))}
           for k, t in enumerate(titles)]
    traffic = [{"insightTrafficSourceType": s, "views": int(base_views * 28 * p)} for s, p in
               [("SHORTS", .62), ("YT_SEARCH", .12), ("SUBSCRIBER", .09), ("BROWSE", .08), ("EXT_URL", .05), ("RELATED_VIDEO", .04)]]
    countries = [{"country": c, "views": int(base_views * 28 * p)} for c, p in
                 [("TR", .71), ("DE", .08), ("AZ", .05), ("NL", .03), ("US", .02), ("FR", .02)]]
    recent = [{"id": f"r{k}", "title": titles[k], "thumb": "",
               "published": (today - dt.timedelta(days=k)).isoformat() + " 19:00",
               "views": int(base_views * rnd.uniform(0.3, 2)), "likes": rnd.randint(20, 400), "comments": rnd.randint(0, 40)}
              for k in range(5)]
    return {"channel": {"id": "demo-" + handle, "title": name, "handle": handle, "thumb": "",
                        "subscribers": base_subs, "views": base_views * 400, "videos": rnd.randint(60, 200)},
            "daily": daily, "top": top, "traffic": traffic, "countries": countries, "recent": recent,
            "warnings": [] if monetized else ["gelir: kanal para kazanmıyor (demo)"]}


# ---------------------------------------------------------------- şifreleme
def encrypt(obj, password):
    salt, iv = os.urandom(16), os.urandom(12)
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=PBKDF2_ITER).derive(password.encode())
    ct = AESGCM(key).encrypt(iv, json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode(), None)
    b = lambda x: base64.b64encode(x).decode()
    return {"v": 1, "iter": PBKDF2_ITER, "salt": b(salt), "iv": b(iv), "ct": b(ct)}


def main():
    demo = "--demo" in sys.argv
    if demo:
        channels = [demo_channel("Uyku Arşivi", "@uykuarsivi", 4820, 9000, True),
                    demo_channel("Kıssa Vakti", "@kissavakti.tv", 1310, 3500, False)]
        password = os.environ.get("PANEL_PASSWORD", "demo1234")
    else:
        password = os.environ["PANEL_PASSWORD"]
        channels = []
        for key in ("REFRESH_TOKEN_1", "REFRESH_TOKEN_2", "REFRESH_TOKEN_3"):
            rt = os.environ.get(key, "").strip()
            if not rt:
                continue
            try:
                channels.append(fetch_channel(rt))
                print(f"[ok] {key}: {channels[-1]['channel']['title']}")
                for w in channels[-1]["warnings"]:
                    print(f"  [uyarı] {w}")
            except Exception as e:  # bir kanal bozulursa diğeri yine güncellensin
                print(f"[HATA] {key}: {e}")
                channels.append({"error": str(e), "key": key})
        if not any("channel" in c for c in channels):
            sys.exit("Hiçbir kanal çekilemedi; eski veri korunuyor.")

    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=3)))
    payload = {"updated": now.strftime("%Y-%m-%d %H:%M"), "demo": demo, "channels": channels}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(encrypt(payload, password), f)
    print("yazıldı:", os.path.abspath(OUT))


if __name__ == "__main__":
    main()
