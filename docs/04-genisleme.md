# Aşama 4: Genişleme (30 gösterge, büyük resim, takvim)

## Ne yaptık?

### 1. Gösterge sayısı 16'dan 30'a çıktı
Eklenenler ve neden:

| Gösterge | Neden |
|---|---|
| Şanghay Bileşik | Çin, dünya büyümesinin ve emtia talebinin büyük kısmı |
| Gümüş, Bakır, Doğalgaz | Bakır "ekonominin doktoru" (büyüme), doğalgaz enerji şokları |
| EUR/USD | Dünyanın en büyük kur çifti |
| Fed politika faizi | Diğer tüm faizlerin çıpası |
| ABD 10Y reel faiz | Enflasyondan arındırılmış faiz; altın ve büyüme hisselerinin asıl rakibi |
| MOVE | Tahvil piyasasının VIX'i |
| Yüksek getirili tahvil farkı | Kredi stresi: şirketlerin borçlanma maliyeti |
| Fed bilançosu, M2 | Sistemdeki para miktarı (likidite) |
| Stablecoin arzı | Kripto piyasasına girmeye hazır "kuru barut" |
| BTC fonlama oranı | Kripto türev piyasasındaki kaldıraç ve yön (Hyperliquid; Binance vadeli API'si ABD sunucularına kapalı) |
| BIST 100 (dolar bazlı) | TL'deki değer kaybından arındırılmış gerçek performans (türetilmiş seri) |

Yeni veri kaynakları: Binance vadeli işlemler (fonlama), DefiLlama (stablecoin).
Haftalık ve aylık seriler için analiz ufukları otomatik ayarlanır (aylık seride "1 gün" yok).

### 2. Büyük resim paneli ([`big_picture.py`](../backend/app/big_picture.py))
Tek tek hareketler yerine **ortamı** okuyan sekiz başlık: para politikası, getiri eğrisi,
likidite, dolar, stres, reel faizler, Türkiye, kripto kaldıracı. Her biri birkaç göstergeyi
birlikte okur, bir durum (ör. "Piyasa faiz indirimi bekliyor") ve yön (destekleyici / nötr /
baskı) üretir. Eşikler kodda açıkça yazılı ve gerekçeli.

### 3. Ekonomik takvim ([`econ_calendar.py`](../backend/app/econ_calendar.py))
- Fed, ECB ve TCMB toplantı tarihleri, resmi sitelerinden elle girildi (kaynak bağlantıları kodda).
- ABD veri açıklamaları (TÜFE, istihdam, GSYH, PCE) `FRED_API_KEY` tanımlıysa FRED'in takvim
  servisinden otomatik çekilir.

## Veri kalitesi: bu aşamada bulunan sorunlar

Yeni göstergeler eklenince veri kalitesi aracı yeni sorunlar buldu. Hepsi gerçek kaynakla
karşılaştırılarak çözüldü:

| Sorun | Çözüm |
|---|---|
| EUR/USD 2008'de ayın 8'inde hatalı değerler (Yahoo) | FRED'deki resmi kurla karşılaştırıldı, `BAD_POINTS` listesine eklendi |
| Stablecoin verisinde 2018'de +%27.280 sıçrama | Seri 2019'dan başlatıldı (`min_date`) |
| Yüksek getirili tahvil farkı FRED'de sadece ~3 yıl | "Son 3 yılın en yükseği" yanıltıcıydı; stres göstergesi **mutlak eşiklere** çevrildi (VIX 30 üstü panik gibi) |
| Doğalgazda 2018 ve 2022'de dev sıçramalar | Kontrol edildi, gerçek (kısa sıkışması), `CONFIRMED_REAL` listesine eklendi |

**Bekleyen inceleme:** Nikkei 1981-09-28, Gümüş 2001-09-19, USD/TRY 2006-05-22 şüpheli
işaretlendi ama henüz bir kaynakla karşılaştırılmadı.

## Bilinen sınırlamalar
- TCMB'nin 2027 ikinci yarı toplantı tarihleri henüz açıklanmadı; açıklanınca
  `CENTRAL_BANK_MEETINGS` listesine eklenmeli.
- Doğalgaz vadeli kontratı ay değişiminde (roll) sıçrama yapabilir; açıklamada belirtildi.
