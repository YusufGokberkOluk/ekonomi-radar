# Aşama 7: Haber sitesi konsepti

## Neden değişti?

İlk arayüz bir "gösterge paneli"ydi: kartlar, tablolar, sayılar. Kullanımda boş ve yavan
hissettirdi; olayları anlamak için ihtiyaç duyulan şey haberdi. Yeni konsept:

> **Gerçek haberler + her haberin yanında piyasa bağlamı + sıra dışı hareketler için otomatik analiz haberleri.**

Örnek: "Bitcoin sert düştü" haberinin altında *Bitcoin 44.048 $ ▼ −%0,58 · Dikkat çekici*
etiketi var; tıklayınca o hareketin tarihteki yeri açılıyor. Sitenin farkı bu bağlantı.

## Parçalar

### 1. Haber akışları ([`news.py`](../backend/app/news.py))
- Bloomberg HT, TRT Haber, Dünya, Habertürk, NTV (RSS/Atom) ve Google Haberler kripto araması.
- Her haberden sadece başlık, en fazla ~260 karakterlik özet, fotoğraf ve bağlantı alınır.
  Haberin tamamı kopyalanmaz; okuyucu yayıncının sitesine gider.
- **Etiketleme:** Haberde geçen piyasalar (Bitcoin, altın, dolar/TL, borsa, Fed, petrol...)
  Türkçe kalıplarla bulunur. Kalıplar bilinçli olarak dar: "13 milyar dolarlık" dolar kuru
  haberi değildir, "beklentilerin altında" altın değildir, "Avrupa'dan altın ödül" de değildir.
  Testlerde bu tuzakların her biri var.
- Akışlar ilk istek geldiğinde, 10 dakikada bir yenilenir. Bir akışa ulaşılamazsa diğerleri
  çalışır, veritabanındaki haberler gösterilmeye devam eder. 14 günden eski haberler silinir.
- Güvenlik: Akışlar güvenilmeyen XML. Python 3.13'ün expat'ı bilinen XML bombalarına karşı
  korumalı; ayrıca `<!ENTITY` içeren belgeler hiç işlenmez.

### 2. Radar analizleri ([`stories.py`](../backend/app/stories.py))
Bir gösterge kendi olağan oynaklığının 2 katından fazla hareket ettiğinde (ve hareket tazeyse)
Türkçe bir haber metni yazılır:
- Başlık: *"Bitcoin'de 2017'den bu yana en sert 8. aylık düşüş"*
- Giriş: ne oldu, ne kadar nadir, bundan büyüğü en son ne zaman.
- Geçmiş: *"Bu büyüklükte 11 aylık düşüş yaşanmış. Bunların 9 tanesinin ardından sonraki 30 günde yükseliş geldi."*
- Aynı anda başka neler oynadı, büyük resim ne diyor.

Metin sadece hesaplanan rakamlardan kurulur; **neden** hakkında tahmin yürütmez (nedenler
gerçek haberlerde). Yapay zekâ gerekmez, maliyetsiz ve tekrarlanabilir.

**Türkçe ekler** ([`turkish.py`](../backend/app/turkish.py)): "2017'den", "2019'dan", "2003'ten"...
Ek, sayının okunuşundaki son kelimeye göre (ünlü uyumu + ünsüz sertleşmesi) kurallı hesaplanır.
Gösterge adlarının ekleri ("Bitcoin'de", "altında", "dolar/TL'nin") elle tanımlı.

**Tazelik kuralı:** Bağlantı sorunu yüzünden güncellenemeyen bir gösterge, iki hafta önceki
hareketini "bugün" diye sunmasın diye: günlük serilerde son 6, haftalıkta 16, aylıkta 75 gün.

### 3. Arayüz
- **Üst bant:** başlıca piyasaların son değeri ve günlük değişimi; güncellenemeyenler soluk ve tarihli.
- **Ana sayfa:** manşet (olağanüstü bir hareket varsa analiz, yoksa piyasayla ilgili en yeni
  fotoğraflı haber), son dakika, öne çıkanlar, Radar analiz bandı, gündem, yan sütun (piyasalar
  + 3 aylık mini grafik, piyasanın havası, kripto gündemi, ajanda, Satoshi'nin cüzdanı).
- **Gündem** (`/gundem`): kategori sekmeleri (borsa, döviz, emtia, faiz, kripto...).
- **Analiz sayfası** (`/analiz/[kod]`): gazete makalesi düzeni, büyük grafik, "rakamlarla" kutusu,
  tarihteki benzerleri tablosu, ilgili haberler.
- Başlıklar serif (Georgia), gövde sans-serif. Yükseliş yeşil ▲, düşüş kırmızı ▼ (renk tek başına
  anlam taşımaz).
- Fotoğraflar yayıncıların sunucusundan gelir; yüklenemezse sitenin desenli yedek görseli çıkar.

## API

| Uç nokta | Açıklama |
|---|---|
| `GET /api/news?limit=&category=&code=&image=` | Son haberler, etiketleriyle. `code=BTC` → Bitcoin haberleri |
| `GET /api/stories` | Radar analizleri, en sıra dışıdan başlayarak |
| `GET /api/stories/{kod}` | Tek analiz (gövde, benzerler, ilgili piyasalar, grafik verisi) |

Elle haber yenileme: `python -m app.news`
