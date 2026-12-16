# Aşama 1: Temel (veri toplama altyapısı)

## Ne yaptık?

Üç ücretsiz kaynaktan 16 göstergenin **tüm geçmişini** indirip veritabanına yazan,
sonra her çalıştığında sadece son günleri güncelleyen bir sistem kurduk. Üstüne
veriyi dışarıya sunan bir API ve veri hatalarını yakalayan bir kontrol ekledik.

Sonuç: Yaklaşık 190.000 günlük veri noktası. En eskisi S&P 500'ün 1927 kaydı.

## Parçalar ve neden böyle yapıldı

### 1. Gösterge kataloğu: `app/indicators.py`
Takip edilen her şey tek bir listede. Kod, gösterge adını değil kataloğu okur.
**Neden:** Yeni gösterge eklemek kod değişikliği değil, bir satırlık veri girişi olsun.

### 2. Toplayıcılar: `app/collectors/`
Her kaynak (Yahoo, FRED, Binance) için ayrı bir modül var ve hepsi aynı şekli
döndürür: `[(tarih, değer), ...]`.
**Neden:** Veri çekme betiği kaynağın ne olduğunu bilmek zorunda kalmaz. Yarın
TCMB EVDS'yi eklemek = yeni bir dosya + bir satır. (Yazılım tasarımında buna
"ortak arayüz / strateji deseni" denir.)

Kaynak seçimleri:
- **Yahoo Finance:** En geniş kapsam (endeksler, emtia, kurlar). Resmi API değil, kırılgan olabilir.
- **FRED:** ABD Merkez Bankası'nın veri servisi, en güvenilir faiz kaynağı. CSV çıktısı anahtarsız.
- **Binance:** Kripto için en likit borsa, anahtarsız herkese açık veri.

### 3. Veritabanı: `app/models.py`
İki tablo: `indicators` (gösterge bilgileri) ve `observations` (gösterge, tarih, değer).
**Neden bu şekilde:** Her gösterge için ayrı tablo yerine tek "uzun" tablo. 16 da olsa
500 de olsa yapı değişmez. (gösterge, tarih) çifti birincil anahtar, kopya satır oluşamaz.

Geliştirmede SQLite (kurulum gerektirmez, tek dosya), yayında PostgreSQL. SQLAlchemy
sayesinde kod ikisinde de aynı çalışır; sadece `DATABASE_URL` değişir.

### 4. Veri çekme: `app/ingest.py`
- `--full`: Tüm geçmişi indirir (ilk kurulum).
- Varsayılan (artımlı): Her göstergenin son tarihinden **10 gün geriye** giderek çeker.
  **Neden geriye:** Kaynaklar son günleri sonradan düzeltebiliyor ve bugünün değeri gün
  içinde değişiyor. Bu pencere yeniden yazılır.
- **Upsert** ("varsa güncelle, yoksa ekle"): Aynı veriyi iki kez çekmek zararsızdır.
  Buna *idempotent* çalışma denir. Zamanlanmış görevler için kritik bir özellik.
- Bir kaynağın hatası diğerlerini durdurmaz. Hata göstergenin `last_error` alanına
  yazılır; arayüz ileride "bu veri güncel değil" uyarısı gösterebilir.

### 5. Veri kalitesi: `app/data_quality.py`
Kontrol sırasında gerçek bir hata bulduk: Yahoo'da **USD/JPY 8 Aralık 2008'de 92,8 → 109,2 → 92,3**
görünüyor. Yen bir günde %17 oynamadı, bu bozuk veri.

İlk fikir otomatik bir kuraldı: "Sert sıçrayıp ertesi gün geri dönen noktayı sil." Ama
bu kural **12 Mart 2020'deki S&P 500 hareketini de** yakaladı. O gün Covid çöküşünde
gerçek bir −%9,5 düşüş, ertesi gün de gerçek bir +%9,3 toparlanma yaşandı. Otomatik
silme gerçek tarihi yok edecekti.

**Karar:** Makine aday bulur, insan karar verir.
- `python -m app.data_quality` şüpheli noktaları raporlar.
- Hatalı olduğu onaylananlar gerekçesiyle `BAD_POINTS` listesine,
  gerçek olduğu doğrulananlar `CONFIRMED_REAL` listesine yazılır.

Ayrıca kontrol edildi: BIST 100'de 2020'deki "iki sıfır atma" Yahoo tarafından geçmişe
dönük düzeltilmiş, seride kırılma yok.

### 6. API: `app/api.py`
FastAPI ile üç uç nokta (bkz. README). FastAPI, yanıt şemalarından otomatik
dokümantasyon üretir: `http://localhost:8000/docs`.

### 7. Testler: `tests/` (17 test)
- Ayrıştırıcılar internete çıkmadan örnek veriyle test edilir.
- Veritabanı testleri bellekte geçici bir SQLite kullanır, gerçek veriye dokunmaz.
- Test edilenler: Upsert kopya oluşturmuyor mu? Artımlı çekme doğru tarihten mi başlıyor?
  Hatalı noktalar siliniyor mu? API doğru değişimi hesaplıyor mu?

## Bilinen eksikler (sonraki aşamalara)

- ~~Faizlerde yüzde değişim anlamsız.~~ 2. aşamada çözüldü: Faizler baz puan.
- ~~Hafta sonları.~~ 2. aşamada çözüldü: Zaman ufukları takvim günüyle tanımlandı.
- **Yahoo kırılganlığı:** yfinance zaman zaman bozulur; hata kaydı var ama yedek kaynak yok.
