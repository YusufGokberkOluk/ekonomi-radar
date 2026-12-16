# Aşama 2: Analiz (bir hareket ne kadar büyük, ne kadar nadir?)

## Ne yaptık?

Her gösterge için son hareketi üç zaman ufkunda (1 gün, 1 hafta, 1 ay) analiz eden
bir modül yazdık: [`backend/app/analysis.py`](../backend/app/analysis.py). Her hareket için:

- **Değişim:** Fiyatlarda %, faizlerde baz puan (bp).
- **Sıra dışılık skoru (z):** Hareketin, o göstergenin tipik oynaklığına oranı.
- **Seviye:** normal (|z|<2), dikkat (2–3), sıra dışı (3–5), aşırı (≥5).
- **Nadirlik:** Tarihte aynı yönde, bundan büyük kaç olay oldu? Son 10 yılda kaç? En son ne zaman?
- **Tarihteki en büyük hareketler** ve her birinden 30 gün sonra ne olduğu.

## Gerçek veride ilk sonuç (5 Aralık 2026)

"Bugün ne oldu?" sıralamasında ilk sırada Bitcoin çıktı:

- **Haftalık:** −%24,9, z = −4,4 (sıra dışı). Ağustos 2017'den bu yana en büyük 11. haftalık düşüş.
  Bundan büyüğü en son Şubat 2026'da yaşanmış (−%25,7).
- **4 Aralık günü:** −%13,9, z = −6,0 (aşırı). 2017'den bu yana en büyük 10. günlük düşüş.

## Tasarım kararları ve nedenleri

### 1. Neden yüzde değil "z" ile sıralıyoruz?
Bitcoin'de %5 düşüş sıradan bir gün, S&P 500'de %5 düşüş ise tarihi bir gün. Ham yüzdeyle
sıralarsak liste her gün kriptoyla dolar. z, her göstergeyi **kendi normaline** göre ölçer.

Oynaklık (standart sapma) son dönemden hesaplanır: günlük değişim için son 1 yıl, haftalık
için 2 yıl, aylık için 3 yıl. Böylece skor piyasanın o anki havasına uyum sağlar.
2020'deki gibi zaten çalkantılı bir dönemde %3'lük hareket, sakin bir dönemdeki kadar
dikkat çekmez.

### 2. İncelenen hareket kendi ölçüsünü şişirmesin
Oynaklık hesaplanırken incelenen hareket dışarıda bırakılır. Bırakılmazsa dev bir düşüş,
hesaplanan oynaklığı da büyütür ve kendi skorunu küçültür. Haftalık ve aylık ufuklarda bu
dışarıda bırakma bir pencere boyunca yapılır, çünkü dünkü haftalık değişim de bugünkü
düşüşün büyük kısmını içerir.

### 3. Üst üste binen pencereler: "olay" sayımı (declustering)
"Tarihte bundan büyük kaç haftalık düşüş oldu?" sorusunun tuzağı şu: Mart 2020 çöküş
haftası, ardışık günlerden bakıldığında 5–6 ayrı "büyük hafta" gibi görünür. Düz
sayarsak bir çöküşü altı kez saymış oluruz.

Çözüm: Hareketler büyükten küçüğe sıralanır, seçilen bir olaya pencere uzunluğundan
yakın olanlar aynı olay sayılıp atlanır. Her olayı en büyük günü temsil eder.

### 4. Zaman ufku takvim günüyle
"1 hafta" = 7 takvim günü önceki son değer. Kripto 7/24, borsalar hafta içi işlem görüyor.
"5 işlem günü" deseydik kriptoda 5 gün, borsada 7 gün kıyaslamış olurduk.

### 5. "Son gün"ün kör noktası
Cumartesi günü Bitcoin'in günlük değişimi küçük olabilir ama cuma günü %14 çökmüş
olabilir. Bu yüzden her gösterge için son 7 gündeki en sıra dışı günlük hareket de
`recent_peak` alanında döner (sadece |z| ≥ 3 ise).

### 6. Faizlerde baz puan
%5,00'den %5,10'a çıkan faiz "+%2" değil, "+10 bp"dir. Faiz grubundaki göstergelerde
tüm hesaplar baz puanla yapılır. Kayan nokta artıkları (5,08 − 5,07 = 1,0000000000000009)
yuvarlanır, yoksa "en az bu büyüklükte" sayımları bozulur.

## Veri kalitesi: Analiz ilerledikçe bulunan yeni hatalar

"Tarihteki en büyük hareketler" listesi, veri hatalarını bulmak için de en iyi araç oldu.
Bir hata varsa listenin tepesine çıkar.

- **USD/JPY 2008-04-08 ve 2008-10-08:** FRED'in resmi kur serisi (DEXJPUS) ile
  karşılaştırıldı. Yahoo'daki değerler %5–10 yanlış, ertesi gün normale dönüyor. **Silindi.**
- Aynı karşılaştırmada %2–3'lük başka farklar da çıktı (Brexit günü, 2022'deki Japonya
  müdahale günleri). Bunlar hata değil, **kapanış saati farkı**: Yahoo günü Londra
  kapanışıyla, FED ise New York öğlen kuruyla kaydediyor. Çalkantılı günlerde aradaki
  birkaç saatte kur %3 oynayabiliyor.
- **Kontrol kuralı iyileştirildi.** İlk kural "ertesi günkü hareket sıçramayı tam siler mi"
  diye bakıyordu. 8 Ekim 2008'de fiyat eski seviyesinin biraz altına indiği için hatayı
  kaçırdı. Yeni kural "ertesi gün fiyat önceki seviyeye ne kadar yakın" diye bakıyor.
- **S&P 500 1935-04-16 (−%10) ve Nasdaq 1984-12-10 (+%4,6):** İkinci bir kaynakla
  doğrulanamadı. Ama sakin dönemler, bilinen bir olay yok ve fiyat ertesi gün tam geri
  dönüyor. **Silindi**, gerekçe koda yazıldı.
- **Gerçek olduğu doğrulananlar:** 1929 Kara Salı, Mart 2020 Covid çöküşü, Ocak 2014
  TCMB acil faiz artırımı, Ağustos 2011 ABD not indirimi (VIX).
- **İnceleme bekleyenler:** Nikkei 1981-09-28, USD/TRY 2006-05-22.

## API

| Uç nokta | Açıklama |
|---|---|
| `GET /api/overview` | Tüm göstergeler, 3 ufukta analiz, sıra dışılık skoruna göre sıralı |
| `GET /api/indicators/{kod}/moves?horizon=1G\|1H\|1A&direction=down\|up&limit=10` | Tarihteki en büyük hareketler ve sonraki 30 gün |

16 göstergenin tamamı yaklaşık 0,8 saniyede hesaplanıyor. Şimdilik önbellek (cache) gerekmedi.

## Testler (23 yeni, toplam 40)

Sentetik (yapay ama tekrarlanabilir) fiyat serileriyle, cevabı önceden bilinen durumlar
test edilir. Örnekler: Ters yöndeki hareket sayılmıyor mu? Aynı çöküş haftasının
günleri tek olay mı sayılıyor? Dev hareket kendi oynaklığını şişiriyor mu? Kripto ve
borsada "1 hafta" aynı anlama mı geliyor?

## Bilinen eksikler ve fikirler

- **BIST 100 TL bazında.** TL değer kaybettikçe endeks nominal olarak yükselir. Dolar bazlı
  BIST (BIST100 / USDTRY) türetilmiş bir gösterge olarak eklenebilir.
- **Bugünün verisi gün içinde değişiyor.** Kripto için son gün henüz kapanmamış bir mum.
  Arayüzde "gün içi" etiketi gösterilmeli.
- **z normal dağılım varsaymaz ama finansal getiriler kalın kuyrukludur.** z = 5 normal
  dağılımda neredeyse imkânsız, piyasalarda ise yılda birkaç kez görülür. Bu yüzden
  arayüzde asıl vurgulanan "tarihte kaç kez oldu" sayısı olmalı. z sıralama için kullanılıyor.
