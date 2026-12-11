"""
Her kanal için BİR KEZ çalıştırılır: tarayıcıda Google girişi açar, kanalı seçersin,
sonunda ekrana REFRESH TOKEN yazar. Onu GitHub Secrets'a REFRESH_TOKEN_1 / _2 olarak eklersin.

Kullanım (Windows'ta, bu klasörde):
    python get_token.py client_secret.json

client_secret.json = Google Cloud Console > Credentials > OAuth client ID (Masaüstü uygulaması)
indirdiğin dosya. Ek kütüphane gerekmez.
"""
import http.server
import json
import secrets
import sys
import threading
import urllib.parse
import urllib.request
import webbrowser

SCOPES = " ".join([
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    "https://www.googleapis.com/auth/yt-analytics-monetary.readonly",
])


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "client_secret.json"
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg = cfg.get("installed") or cfg.get("web")
    client_id, client_secret = cfg["client_id"], cfg["client_secret"]

    result = {}
    state = secrets.token_urlsafe(16)

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if "code" in q and q.get("state", [""])[0] == state:
                result["code"] = q["code"][0]
                msg = "Tamam! Bu sekmeyi kapatip komut penceresine donebilirsin."
            else:
                result["error"] = q.get("error", ["bilinmeyen hata"])[0]
                msg = "Hata: " + result["error"]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(f"<h2 style='font-family:sans-serif'>{msg}</h2>".encode())

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    redirect = f"http://127.0.0.1:{srv.server_port}"
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code",
        "scope": SCOPES, "access_type": "offline", "prompt": "consent select_account", "state": state,
    })
    print("\nTarayici aciliyor. Acilmazsa bu adresi kopyala:\n" + url + "\n")
    print(">>> Girişte KANALI SEÇ ekranında doğru kanalı (Uyku Arşivi / Kıssa Vakti) seç. <<<\n")
    webbrowser.open(url)
    t = threading.Thread(target=srv.handle_request)
    t.start()
    t.join()
    if "code" not in result:
        sys.exit("Giris basarisiz: " + result.get("error", ""))

    data = urllib.parse.urlencode({
        "code": result["code"], "client_id": client_id, "client_secret": client_secret,
        "redirect_uri": redirect, "grant_type": "authorization_code",
    }).encode()
    tok = json.loads(urllib.request.urlopen("https://oauth2.googleapis.com/token", data=data).read())
    if "refresh_token" not in tok:
        sys.exit("Refresh token gelmedi. myaccount.google.com/permissions'dan uygulamayi kaldirip tekrar dene.")

    # Hangi kanal olduğunu göster
    req = urllib.request.Request(
        "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true",
        headers={"Authorization": "Bearer " + tok["access_token"]})
    ch = json.loads(urllib.request.urlopen(req).read())["items"][0]["snippet"]["title"]

    print("=" * 60)
    print("KANAL:", ch)
    print("REFRESH TOKEN (GitHub Secret olarak ekle):\n")
    print(tok["refresh_token"])
    print("=" * 60)


if __name__ == "__main__":
    main()
