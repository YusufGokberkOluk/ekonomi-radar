# Aşama 3: Arayüz ("Bugün ne oldu?")

## Ne yaptık?

Next.js ile Türkçe bir arayüz yazdık ([`frontend/`](../frontend/)). Sayfalar:

| Sayfa | Ne gösterir |
|---|---|
| `/` | Yapay zekâ özeti, öne çıkan hareketler (kart), büyük resim, yaklaşan takvim, Satoshi'nin cüzdanı |
| `/gostergeler` | Tüm göstergeler kategoriye göre tablo halinde |
| `/gosterge/[kod]` | Uzun dönem grafik, son hareketin analizi, tarihteki en büyük düşüş/yükselişler |
| `/olaylar` | Tarihi olay arşivi |
| `/olaylar/[slug]` | Olay etrafında piyasalar (grafik) ve o gün tüm göstergeler |
| `/tarih?d=YYYY-AA-GG` | Herhangi bir günün anlık görüntüsü |
| `/zincir` | Bitcoin genesis adresi: çıkış var mı? |

## Tasarım kararları ve nedenleri

### 1. Sunucu bileşenleri, tarayıcıda sadece grafik
Sayfaların neredeyse tamamı sunucuda üretilir (React Server Components). Tarayıcıya giden
JavaScript sadece grafik bileşeni ([`LineChart.tsx`](../frontend/src/components/LineChart.tsx)).
Backend adresi (`API_URL`) tarayıcıya hiç açılmaz; bu yüzden CORS sorunları da yok.

### 2. Önce iskelet, veri sonra (Cache Components + Suspense)
Next.js 16'nın `cacheComponents` modu açık. Her sayfanın başlıkları ve açıklamaları derleme
anında hazır HTML olarak üretilir, veri bölümleri `<Suspense>` içinde ayrı ayrı akar. Yani:
- Sayfa anında açılır, veri bölümleri yüklenirken iskelet gösterilir.
- Bir bölüm hata verirse (ör. blokzincir servisi kapalı) sayfanın geri kalanı çalışır
  (`tryApi` hata fırlatmak yerine hata kartı döndürür).

### 3. Renk ve erişilebilirlik kuralları
- Renkler göreve göre adlandırıldı (`--ink`, `--muted`, `--surface`...); açık ve koyu tema
  ayrı ayrı seçildi, otomatik ters çevirme yok.
- Grafik serileri renk körlüğü doğrulamasından geçmiş sabit bir sırayla renklenir.
- Durum renkleri (dikkat / sıra dışı / aşırı) sadece durum için kullanılır ve **her zaman
  simge + yazıyla** birlikte gelir: üçgen = dikkat, eşkenar dörtgen = sıra dışı, sekizgen = aşırı.
  Renk körü bir kullanıcı da seviyeyi okuyabilir.
- Artış/azalışı kırmızı-yeşil ile değil, ▲/▼ ve işaretle gösteriyoruz. (Kırmızı-yeşil ayrımı en yaygın
  renk körlüğü türünde kayboluyor; ayrıca Çin gibi piyasalarda kırmızı yükseliş demek.)
- Her grafiğin bir "Tablo görünümü" ikizi var.

### 4. Grafikler
- TradingView'in açık kaynak `lightweight-charts` kütüphanesi: on binlerce noktayı (S&P 500'de
  1927'den beri ~25.000 gün) akıcı çizer.
- **Tek eksen kuralı:** Olay sayfasında BTC (dolar) ile VIX (puan) aynı grafikte; ikisi de olay
  öncesi = 100 olacak şekilde endekslendi. Faizler endekslenemez (%2'den %1'e düşüş "−%50" değil,
  −100 baz puandır), bu yüzden ayrı grafikte baz puan olarak çizilir. İki farklı y ekseni yok.
- Fare tekerleği sayfayı kaydırır, grafiği yakınlaştırmaz (aralık düğmeleri bunun için var).
- Uzun dönem için logaritmik ölçek seçeneği: 1930'daki 20 puanlık düşüş ile 2020'deki 2000
  puanlık düşüş log ölçekte doğru oranda görünür.

### 5. Türkçe cümleler
Nadirlik bilgisi tek cümleye çevrilir: *"2017 yılından bu yana en büyük 10. günlük düşüş"*.
Türkçe ek uyumu ("2017'den" / "2008'den") yıl sayısına göre değiştiği için "… yılından bu yana"
kalıbını kullandık; her yılda doğru okunur.

## Bilinen sınırlamalar
- Aylık göstergelerde (M2) "1 gün" ve "1 hafta" sütunları boş kalır; bu beklenen davranış.
- Grafik verisi sayfa ile birlikte gönderilir; çok uzun serilerde (S&P 500) sayfa ~600 KB olur.
  Gerekirse eski veriyi haftalığa indirgeyerek küçültülebilir.
