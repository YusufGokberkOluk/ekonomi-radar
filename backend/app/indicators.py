"""Takip edilen göstergelerin listesi (katalog).

Yeni bir gösterge eklemek için buraya bir satır eklemek yeterli; bir sonraki veri
çekme çalışmasında veritabanına kaydedilir ve geçmişi indirilir.

Birim "yuzde" olan göstergelerde (faizler, faiz farkları, fonlama oranı) değişimler
baz puanla (bp) hesaplanır; diğerlerinde yüzde (%).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class IndicatorSpec:
    code: str           # sitede kullanılan kısa kod
    name: str           # ekranda görünen ad
    category: str       # borsa | emtia | kur | faiz | risk | likidite | kripto
    source: str         # yahoo | fred | binance | binance_funding | defillama | derived
    source_symbol: str  # kaynağın kendi sembolü (derived için "A/B" formülü)
    unit: str           # puan | usd | try | jpy | yuzde | milyar_usd ...
    description: str    # neden takip ediyoruz
    frequency: str = "gunluk"  # gunluk | haftalik | aylik
    scale: float = 1.0         # kaynaktan gelen değer bununla çarpılır (birim dönüşümü)
    min_date: str | None = None  # bu tarihten önceki veri güvenilmezse atılır


CATEGORY_LABELS = {
    "borsa": "Borsalar",
    "emtia": "Emtia",
    "kur": "Kurlar",
    "faiz": "Faizler",
    "risk": "Risk ve stres",
    "likidite": "Likidite",
    "kripto": "Kripto",
}


CATALOG: list[IndicatorSpec] = [
    # --- Borsalar ---
    IndicatorSpec("SP500", "S&P 500", "borsa", "yahoo", "^GSPC", "puan",
                  "ABD'nin en büyük 500 şirketi. Küresel risk iştahının ana göstergesi."),
    IndicatorSpec("NASDAQ", "Nasdaq Composite", "borsa", "yahoo", "^IXIC", "puan",
                  "Teknoloji ağırlıklı ABD endeksi. Faizlere ve kriptoya duyarlı."),
    IndicatorSpec("BIST100", "BIST 100", "borsa", "yahoo", "XU100.IS", "puan",
                  "Borsa İstanbul'un ana endeksi (TL bazında). TL değer kaybettikçe nominal olarak şişer."),
    IndicatorSpec("DAX", "DAX", "borsa", "yahoo", "^GDAXI", "puan",
                  "Almanya borsası; Avrupa ekonomisinin nabzı."),
    IndicatorSpec("NIKKEI", "Nikkei 225", "borsa", "yahoo", "^N225", "puan",
                  "Japonya borsası; yen hareketleriyle sıkı bağlantılı."),
    IndicatorSpec("SHANGHAI", "Şanghay Bileşik", "borsa", "yahoo", "000001.SS", "puan",
                  "Çin borsası; dünyanın ikinci büyük ekonomisi ve emtia talebinin kaynağı."),
    # --- Emtia ---
    IndicatorSpec("GOLD", "Altın (ons)", "emtia", "yahoo", "GC=F", "usd",
                  "Güvenli liman. Reel faiz düşünce ve dolar zayıflayınca güçlenir."),
    IndicatorSpec("SILVER", "Gümüş (ons)", "emtia", "yahoo", "SI=F", "usd",
                  "Hem değerli metal hem sanayi metali; altından daha oynak."),
    IndicatorSpec("BRENT", "Brent Petrol", "emtia", "yahoo", "BZ=F", "usd",
                  "Enflasyon ve jeopolitik risk göstergesi."),
    IndicatorSpec("COPPER", "Bakır", "emtia", "yahoo", "HG=F", "usd",
                  "'Dr. Bakır': sanayide her yerde kullanıldığı için küresel büyümenin habercisi sayılır."),
    IndicatorSpec("NATGAS", "Doğalgaz (ABD)", "emtia", "yahoo", "NG=F", "usd",
                  "Enerji fiyatları ve hava koşullarına çok duyarlı, çok oynak. Not: Sürekli vadeli seri, "
                  "kontrat vadesi dolarken bir sonraki kontrata geçer; bu günlerde yapay sıçramalar görülebilir."),
    # --- Kurlar ---
    IndicatorSpec("DXY", "Dolar Endeksi (DXY)", "kur", "yahoo", "DX-Y.NYB", "puan",
                  "Doların büyük para birimlerine karşı gücü. Güçlü dolar riskli varlıkları baskılar."),
    IndicatorSpec("EURUSD", "EUR/USD", "kur", "yahoo", "EURUSD=X", "usd",
                  "Dünyanın en çok işlem gören paritesi; DXY'nin yarısından fazlası euro."),
    IndicatorSpec("USDTRY", "USD/TRY", "kur", "yahoo", "TRY=X", "try",
                  "Dolar/TL kuru."),
    IndicatorSpec("USDJPY", "USD/JPY", "kur", "yahoo", "JPY=X", "jpy",
                  "Yen carry trade göstergesi. Sert yen yükselişleri küresel satışları tetikleyebilir."),
    # --- Faizler ---
    IndicatorSpec("FEDFUNDS", "Fed Politika Faizi", "faiz", "fred", "DFF", "yuzde",
                  "ABD Merkez Bankası'nın belirlediği gecelik faiz; paranın küresel fiyatı."),
    IndicatorSpec("US2Y", "ABD 2 Yıllık Tahvil Faizi", "faiz", "fred", "DGS2", "yuzde",
                  "Piyasanın Fed faiz beklentisini en iyi yansıtan vade."),
    IndicatorSpec("US10Y", "ABD 10 Yıllık Tahvil Faizi", "faiz", "fred", "DGS10", "yuzde",
                  "Dünyanın referans faizi; hisse, altın ve kripto değerlemelerini etkiler."),
    IndicatorSpec("US10Y2Y", "ABD Getiri Eğrisi (10Y-2Y)", "faiz", "fred", "T10Y2Y", "yuzde",
                  "Negatife dönmesi (ters eğri) tarihsel olarak resesyon habercisi."),
    IndicatorSpec("REAL10Y", "ABD 10 Yıllık Reel Faiz", "faiz", "fred", "DFII10", "yuzde",
                  "Enflasyondan arındırılmış faiz. Yükselmesi altın ve büyüme hisseleri için baskı demektir."),
    # --- Risk ve stres ---
    IndicatorSpec("VIX", "VIX Korku Endeksi", "risk", "yahoo", "^VIX", "puan",
                  "S&P 500 opsiyonlarından türetilen beklenen oynaklık. 30 üstü panik bölgesi."),
    IndicatorSpec("MOVE", "MOVE Tahvil Oynaklığı", "risk", "yahoo", "^MOVE", "puan",
                  "Tahvil piyasasının VIX'i. Faiz belirsizliği arttıkça yükselir."),
    IndicatorSpec("HYSPREAD", "Yüksek Getirili Tahvil Farkı", "risk", "fred", "BAMLH0A0HYM2", "yuzde",
                  "Riskli şirketlerin borçlanma maliyetinin devlet tahviline farkı. Açılıyorsa kredi stresi var."),
    # --- Likidite ---
    IndicatorSpec("FEDBS", "Fed Bilançosu", "likidite", "fred", "WALCL", "milyar_usd",
                  "Fed'in varlıkları. Büyümesi (QE) piyasaya para pompalamak, küçülmesi (QT) çekmek demek.",
                  frequency="haftalik", scale=0.001),
    IndicatorSpec("M2", "ABD M2 Para Arzı", "likidite", "fred", "M2SL", "milyar_usd",
                  "Ekonomideki geniş tanımlı para miktarı.", frequency="aylik"),
    IndicatorSpec("STABLES", "Stablecoin Arzı", "likidite", "defillama", "peggedUSD", "milyar_usd",
                  "Dolara endeksli kripto paraların toplam arzı; kripto piyasasına giren 'kuru barut'.",
                  scale=1e-9, min_date="2019-01-01"),  # DefiLlama'nın 2018 verisi eksik/tutarsız
    # --- Kripto ---
    IndicatorSpec("BTC", "Bitcoin", "kripto", "binance", "BTCUSDT", "usd",
                  "En büyük kripto varlık; küresel likiditeye çok duyarlı."),
    IndicatorSpec("ETH", "Ethereum", "kripto", "binance", "ETHUSDT", "usd",
                  "İkinci büyük kripto varlık."),
    IndicatorSpec("BTCFUND", "BTC Fonlama Oranı (yıllık)", "kripto", "hyperliquid_funding", "BTC", "yuzde",
                  "Vadeli işlemlerde long'ların short'lara ödediği oran (Hyperliquid). Çok yüksekse kaldıraç "
                  "birikmiş, ani düşüşte zincirleme tasfiye riski var."),
    # --- Türetilmiş (diğerlerinden hesaplanır; listenin sonunda olmalı) ---
    IndicatorSpec("BIST100USD", "BIST 100 (Dolar bazlı)", "borsa", "derived", "BIST100/USDTRY", "usd",
                  "BIST 100 / USDTRY. TL'deki değer kaybını ayıklar; yabancı yatırımcının gördüğü getiri."),
]

CATALOG_BY_CODE = {s.code: s for s in CATALOG}
