# Aşama 5: Yayına alma

Tüm yapılandırma dosyaları hazır. Geriye kalan, hesap açıp bağlamak. Hepsi ücretsiz katmanda.

```
GitHub Actions (her saat) ──▶ Supabase PostgreSQL ◀── Render (FastAPI) ◀── Vercel (Next.js) ◀── kullanıcı
   python -m app.ingest
```

| Parça | Servis | Dosya |
|---|---|---|
| Veritabanı | Supabase (PostgreSQL, 500 MB) | — |
| Veri güncelleme | GitHub Actions, saatlik | [`.github/workflows/ingest.yml`](../.github/workflows/ingest.yml) |
| Testler | GitHub Actions, her push'ta | [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) |
| API | Render | [`render.yaml`](../render.yaml) |
| Arayüz | Vercel | [`frontend/`](../frontend/) |

## Adım adım

### 1. GitHub
Depoyu GitHub'a yükleyin (herkese açık depo, Actions dakikalarını sınırsız yapar):
```powershell
git remote add origin https://github.com/KULLANICI/ekonomi-radar.git
git push -u origin main
```

### 2. Supabase (veritabanı)
1. supabase.com'da yeni proje açın.
2. **Connect** düğmesi → **Session pooler** bağlantı adresini kopyalayın
   (`postgresql://postgres.xxx:ŞİFRE@aws-0-....pooler.supabase.com:5432/postgres`).
   - Neden "session pooler"? Doğrudan bağlantı sadece IPv6 destekler; GitHub Actions ve Render
     IPv4 kullanır. "Transaction pooler" (6543) ise psycopg'nin hazır sorgularıyla uyumsuz.
3. İlk yükleme (bilgisayarınızdan, ~2-3 dk):
   ```powershell
   cd backend
   $env:DATABASE_URL = "postgresql://..."
   python -m app.ingest --full
   ```
   Tablolar otomatik oluşur. 30 gösterge, ~250 bin satır, ~30 MB.

### 3. GitHub Actions (saatlik güncelleme)
Depo → Settings → Secrets and variables → Actions:
- `DATABASE_URL`: Supabase adresi
- `FRED_API_KEY` (isteğe bağlı): fred.stlouisfed.org'dan ücretsiz; takvime ABD veri açıklamalarını ekler

Actions sekmesinden "Veri güncelle" iş akışını bir kez elle çalıştırıp kontrol edin.

### 4. Render (API)
1. render.com → New → **Blueprint** → depoyu seçin. `render.yaml` okunur.
2. Ortam değişkenleri:
   - `DATABASE_URL`: Supabase adresi
   - `CORS_ORIGINS`: Vercel adresi (ör. `https://ekonomi-radar.vercel.app`)
   - `FRED_API_KEY`: isteğe bağlı
   - `ANTHROPIC_API_KEY`: isteğe bağlı, yapay zekâ özeti için (console.anthropic.com → API Keys)
3. `https://ekonomi-radar-api.onrender.com/api/health` → `{"status":"ok"}` dönmeli.

> Render ücretsiz katmanında servis 15 dk kullanılmazsa uyur; ilk istek ~30-60 sn sürer.
> Arayüz bu sırada iskeleti gösterir, veri gelince doldurur.

### 5. Vercel (arayüz)
1. vercel.com → Add New → Project → depoyu seçin.
2. **Root Directory:** `frontend`
3. Ortam değişkeni: `API_URL` = Render adresi (sonunda `/` olmadan).
4. Deploy.

## Yapay zekâ özeti maliyeti
Özet her veri günü için **bir kez** üretilip veritabanına yazılır; sayfa her açıldığında
yeniden üretilmez. Günde bir istek, birkaç bin token. Model: Claude Opus 5.5; sunucu tarafı
yedek model (fallback) açık, model yoğunsa istek yine yanıtlanır.

Kendi bilgisayarınızda denemek için anahtar oluşturmanıza gerek yok:
```powershell
ant auth login   # ya da $env:ANTHROPIC_API_KEY = "..."
```
