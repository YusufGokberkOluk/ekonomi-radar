# Ekonomi Radar

Ekonomi haberlerini **piyasa bağlamıyla** sunan bir haber sitesi. Türk ekonomi basınından
haberler, her haberin altında haberde geçen piyasaların o anki durumu ve nadirliği, sıra dışı
hareketler için de verilerden otomatik yazılan "Radar analiz" haberleri. Her hareket için üç
soruya cevap arar:

1. **Ne kadar büyük?** Tarihteki benzer hareketlerle kıyaslar: *"2017'den bu yana en büyük 10. günlük düşüş, bundan büyüğü en son Şubat 2026'da"*.
2. **Neden oldu?** Aynı anda başka hangi göstergelerin oynadığını ve genel ortamı (faiz, likidite, dolar, stres) gösterir.
3. **Nereye yayılır?** Geçmişteki benzer olaylarda diğer piyasaların ne yaptığını ve sonraki 30 günü gösterir.

## Durum

| Aşama | İçerik | Durum |
|---|---|---|
| 1. Temel | Veri toplama, veritabanı, API, veri kalitesi | ✅ |
| 2. Analiz | Sıra dışılık skoru, tarihsel kıyas | ✅ |
| 3. Arayüz | "Bugün ne oldu?", gösterge sayfaları, grafikler (Next.js) | ✅ |
| 4. Genişleme | 30 gösterge, büyük resim paneli, ekonomik takvim | ✅ |
| 5. Yayın | GitHub Actions, Supabase, Render, Vercel yapılandırması | ✅ (hesaplar bağlanınca canlı) |
| 6. İleri | Olay arşivi, "tarihte bir gün", Satoshi'nin cüzdanı, yapay zekâ özeti | ✅ |
| 7. Haber sitesi | Haber akışları + piyasa etiketleri, otomatik analiz haberleri, gazete düzeni | ✅ |

Her aşamanın notları ve tasarım kararları [`docs/`](docs/) klasöründe:
[temel](docs/01-temel.md) · [analiz](docs/02-analiz.md) · [arayüz](docs/03-arayuz.md) ·
[genişleme](docs/04-genisleme.md) · [yayın](docs/05-yayin.md) · [ileri](docs/06-ileri.md) ·
[haber sitesi](docs/07-haber-sitesi.md)

## Mimari

```
Veri kaynakları           Python (backend/)                         Arayüz (frontend/)
 Yahoo Finance  ─┐       ┌──────────────────────┐
 FRED           ─┤       │ toplayıcılar         │
 Binance        ─┼─────▶ │ veri kalitesi        │ ─▶ Veritabanı ─▶ FastAPI ─▶ Next.js
 DefiLlama      ─┤       │ analiz, büyük resim  │    (SQLite /
 mempool.space  ─┤       │ olaylar, takvim      │     PostgreSQL)
 Claude API     ─┘       │ yapay zekâ özeti     │
                         └──────────────────────┘
```

**Teknolojiler:** Python 3.13, FastAPI, SQLAlchemy 2, pandas, pytest · Next.js 16 (React Server
Components, Cache Components), TypeScript, Tailwind CSS 4, lightweight-charts · GitHub Actions,
Supabase, Render, Vercel · Claude API.

## Takip edilen göstergeler (30)

| Grup | Göstergeler | Kaynak |
|---|---|---|
| Borsa | S&P 500, Nasdaq, BIST 100, BIST 100 (dolar bazlı), DAX, Nikkei 225, Şanghay | Yahoo |
| Emtia | Altın, gümüş, Brent petrol, bakır, doğalgaz | Yahoo |
| Kur | Dolar endeksi (DXY), EUR/USD, USD/TRY, USD/JPY | Yahoo |
| Faiz | Fed politika faizi, ABD 2Y, 10Y, getiri eğrisi (10Y-2Y), 10Y reel faiz | FRED |
| Risk | VIX, MOVE, yüksek getirili tahvil farkı | Yahoo, FRED |
| Likidite | Fed bilançosu, M2, stablecoin arzı | FRED, DefiLlama |
| Kripto | Bitcoin, Ethereum, BTC fonlama oranı | Binance, Hyperliquid |

Yeni gösterge eklemek: [`backend/app/indicators.py`](backend/app/indicators.py) içine bir satır.

## Kurulum ve çalıştırma

Gereksinim: Python 3.12+, Node.js 22+

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m app.ingest --full     # ilk kurulum: tüm geçmişi indir (~2 dk)
uvicorn app.api:app --reload    # API: http://localhost:8000/docs
```

```powershell
cd frontend
npm install
npm run dev                     # http://localhost:3000
```

Diğer komutlar (backend klasöründe):

```powershell
python -m app.ingest            # güncelleme: sadece son günler
python -m app.data_quality      # şüpheli veri noktalarını raporla
python -m app.news              # haber akışlarını hemen yenile
pytest                          # testler
```

Yapay zekâ özeti için (isteğe bağlı): `ant auth login` ya da `ANTHROPIC_API_KEY`.

## API

| Uç nokta | Açıklama |
|---|---|
| `GET /api/health` | Servis ayakta mı |
| `GET /api/meta` | Gösterge/gözlem sayısı, son güncelleme |
| `GET /api/indicators` | Tüm göstergeler: son değer, günlük değişim, hata durumu |
| `GET /api/indicators/{kod}/series?start=&end=` | Tarihsel seri |
| `GET /api/indicators/{kod}/analysis` | Tek göstergenin hareket analizi |
| `GET /api/indicators/{kod}/moves?horizon=1G\|1H\|1A&direction=down\|up&limit=` | Tarihteki en büyük hareketler ve sonraki 30 gün |
| `GET /api/overview` | "Bugün ne oldu?": tüm göstergeler sıra dışılık skoruna göre |
| `GET /api/big-picture` | Büyük resim: 8 başlıkta piyasa ortamı |
| `GET /api/calendar?days=60` | Yaklaşan merkez bankası kararları ve veri açıklamaları |
| `GET /api/snapshot?date=YYYY-AA-GG` | Herhangi bir günün anlık görüntüsü (o güne kadarki veriyle) |
| `GET /api/events`, `/api/events/{slug}` | Tarihi olay arşivi ve olay detayı |
| `GET /api/onchain/genesis` | Bitcoin genesis adresi: çıkış var mı |
| `GET /api/summary` | Yapay zekâ özeti (veri günü başına bir kez üretilir) |
| `GET /api/news?category=&code=` | Ekonomi haberleri ve haberde geçen piyasalar (10 dakikada bir yenilenir) |
| `GET /api/stories`, `/api/stories/{kod}` | Radar analizleri: sıra dışı hareketlerden otomatik haberler |

## Ayarlar (ortam değişkenleri)

| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `DATABASE_URL` | `backend/data/radar.db` (SQLite) | Yayında PostgreSQL adresi |
| `CORS_ORIGINS` | `http://localhost:3000` | API'ye erişebilecek arayüz adresleri (virgülle) |
| `FRED_API_KEY` | — | İsteğe bağlı; takvime ABD veri açıklamalarını ekler |
| `ANTHROPIC_API_KEY` | — | İsteğe bağlı; yapay zekâ özeti (yerelde `ant auth login` da olur) |
| `API_URL` (frontend) | `http://localhost:8000` | Arayüzün backend adresi |

Bu site bilgilendirme amaçlıdır, yatırım tavsiyesi değildir.
