# Kanal Paneli — Uyku Arşivi + Kıssa Vakti

İki YouTube kanalının analizlerini tek yerde toplar:

- **Web paneli** (`docs/index.html`) — telefondan ve bilgisayardan açılır, şifreyle korunur
- **Android widget** (`android/`) — ana ekranda abone + son 28 gün özeti
- **Otomatik güncelleme** — GitHub Actions 3 saatte bir verileri çeker

```
YouTube API ──(3 saatte bir, GitHub Actions)──> docs/data.enc.json (şifreli)
                                                     │
                                  ┌──────────────────┴─────────────────┐
                            Web paneli (GitHub Pages)          Android widget
```

Veri dosyası **AES-256 ile şifreli**, repo herkese açık olsa bile şifreyi bilmeyen gelir/izlenme sayılarını göremez.

---

## Kurulum (bir kez, ~20 dk)

### 1) GitHub reposu
1. GitHub'da yeni **Public** repo aç: `yt-panel`
2. Bu klasördeki her şeyi yükle (`.github` klasörü dahil)
3. **Settings → Pages → Branch: `main`, klasör: `/docs`** → Save
4. Birkaç dakika sonra `https://canokuyucu.github.io/yt-panel/` açılır. İçinde **demo veri** var, şifresi `demo1234`.

### 2) Google Cloud (API erişimi)
1. https://console.cloud.google.com → yeni proje: `kanal-paneli`
2. **APIs & Services → Library**'den ikisini aç: **YouTube Data API v3** ve **YouTube Analytics API**
3. **OAuth consent screen** → External → uygulama adı "Kanal Paneli", e-postan
4. ⚠️ **Audience / Publishing status → "Publish app" (In production)** yap.
   Testing modunda kalırsa token'lar **7 günde bir ölür**, panel durur. Google doğrulaması gerekmez; sadece giriş ekranında "doğrulanmamış uygulama" uyarısı çıkar.
5. **Credentials → Create credentials → OAuth client ID → Desktop app** → JSON'u indir, adını `client_secret.json` yap.

### 3) Her kanal için token al (Windows PC'de)
`tools` klasörüne `client_secret.json`'u koy, komut penceresinde:
```
python get_token.py client_secret.json
```
- Tarayıcı açılır → Google hesabın → **kanal seçme ekranında Uyku Arşivi'ni seç**
- "Google bu uygulamayı doğrulamadı" → **Gelişmiş → Kanal Paneli'ne git**
- Ekrana yazılan uzun `REFRESH TOKEN`'ı kopyala
- Aynı komutu **bir daha** çalıştır, bu sefer **Kıssa Vakti**'ni seç

### 4) GitHub Secrets
Repo → **Settings → Secrets and variables → Actions → New repository secret**:

| Ad | Değer |
|---|---|
| `GOOGLE_CLIENT_ID` | client_secret.json içindeki `client_id` |
| `GOOGLE_CLIENT_SECRET` | client_secret.json içindeki `client_secret` |
| `REFRESH_TOKEN_1` | Uyku Arşivi token'ı |
| `REFRESH_TOKEN_2` | Kıssa Vakti token'ı |
| `PANEL_PASSWORD` | Panel/widget şifren (istediğin bir şey) |

### 5) İlk güncelleme
**Actions → "Verileri guncelle" → Run workflow.** Yeşil tik gelince paneli kendi şifrenle aç. Sonrası otomatik.

### 6) Android widget
1. **Actions → "Widget APK derle" → Run workflow** → bitince alttaki **KanalPaneli-widget** dosyasını indir, telefona kur
2. Uygulamayı aç → adres `https://canokuyucu.github.io/yt-panel/`, şifren → **Kaydet ve dene**
3. Ana ekrana uzun bas → **Widget'lar → Kanal Paneli**
   - Widget'a dokun: web paneli açılır · **⟳**: hemen yenile
   - Android kendisi de 3 saatte bir yeniler

Panelin kendisini de ana ekrana koyabilirsin: Chrome'da paneli aç → ⋮ → **Ana ekrana ekle**.

---

## Bilinmesi gerekenler
- **Analytics verileri 2–3 gün geriden gelir** (YouTube Studio'da da öyle). Abone ve toplam izlenme anlıktır.
- **Gelir** sadece para kazanan kanalda görünür; diğerinde "Para kazanmıyor" yazar.
- **Gösterim (impression) ve TO (tıklama oranı)** YouTube Analytics API'de kanal raporu olarak verilmiyor, o yüzden panelde yok.
- Kota: günde ~1.700 birim harcar, ücretsiz sınır 10.000.
- Üçüncü kanal eklemek istersen: `REFRESH_TOKEN_3` secret'ı ekle ve `update-data.yml`'deki env listesine bir satır yaz.
- Widget APK her derlemede farklı imzalanır; yeni sürümü kurmadan önce eskisini kaldırman gerekebilir.

Yerelde demo veri üretmek: `pip install cryptography && python scripts/fetch.py --demo`
