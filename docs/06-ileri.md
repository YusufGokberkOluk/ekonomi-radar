# Aşama 6: Olay sayfaları, blokzincir, yapay zekâ özeti

## 1. Olay arşivi ([`events.py`](../backend/app/events.py))

17 tarihi olay: Kara Pazartesi 1987, Türkiye 2001, Lehman 2008, ABD not indirimi 2011,
Taper tantrum 2013, Çin devalüasyonu 2015, Brexit, Volmageddon 2018, TL krizi 2018, Covid,
negatif petrol, KKM, LUNA, FTX, SVB, yen carry trade 2024, gümrük tarifeleri 2025.

Her olay sayfası iki şey gösterir:
- **O gün tüm göstergeler**, *sadece o güne kadarki veriyle* analiz edilmiş halde. Örneğin
  Covid gününe bakarken sistem 2021'i "bilmez". Bu, geriye dönük bakışta en sık yapılan hatayı
  (geleceği bilerek değerlendirme) önler.
- **Sonraki 30 gün:** Panik dip miydi, devam mı etti?

Aynı analiz `/tarih` sayfasında herhangi bir gün için yapılabilir.

Yeni olay eklemek: `EVENTS` listesine bir satır (tarih, başlık, kısa özet, grafikte gösterilecek
göstergeler).

## 2. Blokzincir: Satoshi'nin cüzdanı ([`onchain.py`](../backend/app/onchain.py))

Bitcoin'in genesis adresi (`1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa`) blockstream.info
(yedeği mempool.space) üzerinden izlenir. Bu siteler Render'a cevap vermediği için veriyi saatlik
veri çekme işi alıp veritabanına yazar, API oradan okur. Adrese gelen işlemler sembolik bağışlardır; önemli olan **çıkış** olup olmadığı.
Çıkış olursa `satoshi_moved: true` döner ve arayüz bunu kırmızı uyarıyla gösterir.

İlk konuşmamızdaki örnek ("Satoshi'nin hesabında hareketler oldu") için ilk bakılacak yer burası.
Not: Satoshi'ye atfedilen BTC'ler binlerce adrese dağılmış durumda; burada en sembolik olanı
izleniyor. Hepsini izlemek için bir blokzincir veri sağlayıcısı (ör. Arkham) gerekir.

## 3. Yapay zekâ özeti ([`summary.py`](../backend/app/summary.py))

Ana sayfanın en üstünde, günün tablosunu 120-180 kelimeyle anlatan Türkçe bir özet.

**Halüsinasyona karşı önlemler:**
- Modele sadece bizim hesapladığımız rakamlar (z skorları, nadirlik, büyük resim) verilir.
- Talimat: "Verilmeyen nedenleri uydurma, haber bilgisi ekleme, yatırım tavsiyesi verme."
- Arayüzde not: "Rakamlar aşağıdaki tablolardan gelir; nedenler yorumdur."

**Maliyet:** Özet veri tarihi başına bir kez üretilir ve veritabanında saklanır.

**Dayanıklılık:** Kimlik bilgisi yoksa ya da API hata verirse site çalışmaya devam eder, özet
kutusu nedenini yazar.

## Sonraki fikirler
- Korelasyon paneli: "Bitcoin bu hafta Nasdaq ile mi, altınla mı birlikte hareket ediyor?"
- Kullanıcıya bildirim: bir gösterge "aşırı" seviyeye çıkınca e-posta / Telegram.
- Olay arşivini otomatik genişletmek: tarihteki en büyük 50 günü bulup olay adayı önermek.
- Bekleyen veri kalitesi incelemeleri (bkz. [04-genisleme.md](04-genisleme.md)).
