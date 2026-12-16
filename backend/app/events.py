"""Tarihsel olay arşivi.

Her olayın bir "anahtar günü" var: piyasaların en sert tepki verdiği gün. Olay
sayfası o gün tüm göstergelerin ne yaptığını (o güne kadarki veriyle, geleceği
bilmeden) ve sonraki 30 günde ne olduğunu gösterir.

Yeni olay eklemek için listeye bir giriş eklemek yeterli. Özetler bilinçli olarak
kısa ve olgusal tutuldu.
"""

import datetime as dt
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Event:
    slug: str
    date: dt.date
    title: str
    summary: str
    tags: tuple[str, ...]
    focus: tuple[str, ...]  # grafikte gösterilecek göstergeler
    links: tuple[str, ...] = field(default_factory=tuple)


def _d(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


EVENTS: list[Event] = [
    Event("kara-pazartesi-1987", _d("1987-10-19"), "Kara Pazartesi",
          "S&P 500 tek günde %20,5 düştü. Bu, tarihin en büyük günlük düşüşü. Bilgisayarlı program "
          "ticareti ve 'portföy sigortası' stratejileri, düşüş başladıkça otomatik satış yaparak "
          "çöküşü hızlandırdı. Ertesi gün düşüş Tokyo'ya sıçradı. Fed'in likidite sözüyle piyasalar "
          "aylar içinde toparlandı.",
          ("çöküş", "ABD"), ("SP500", "NIKKEI", "US10Y", "DXY")),
    Event("turkiye-2001-krizi", _d("2001-02-21"), "Türkiye 2001 krizi",
          "Cumhurbaşkanı ile Başbakan arasında MGK toplantısında yaşanan tartışma, zaten kırılgan olan "
          "bankacılık sistemine güveni çökertti. Gecelik faizler dört-beş haneli yüzdelere fırladı, "
          "BIST bir günde %18 düştü. Ertesi gün TL dalgalanmaya bırakıldı ve sert değer kaybetti.",
          ("kriz", "Türkiye", "kur"), ("BIST100",)),
    Event("lehman-2008", _d("2008-09-15"), "Lehman Brothers iflası",
          "ABD'nin dördüncü büyük yatırım bankası iflas başvurusu yaptı. Konut kredisi kaynaklı kriz "
          "küresel bir finans krizine dönüştü. Bankalar birbirine borç vermeyi kesti, sonraki "
          "haftalarda tüm riskli varlıklar çöktü, devletler ve merkez bankaları devasa kurtarma "
          "paketleri açıkladı.",
          ("kriz", "banka", "ABD"), ("SP500", "VIX", "GOLD", "US10Y", "USDTRY", "BIST100")),
    Event("abd-not-indirimi-2011", _d("2011-08-08"), "ABD'nin kredi notunun düşürülmesi",
          "S&P, borç tavanı krizinin ardından ABD'nin AAA notunu ilk kez düşürdü. Hafta sonundan sonraki "
          "ilk işlem gününde hisseler %6'dan fazla düştü, VIX 48'e fırladı. Paradoks: Yatırımcılar "
          "güvenli liman olarak yine ABD tahvillerine koştu ve faizler düştü.",
          ("ABD", "borç"), ("SP500", "VIX", "GOLD", "US10Y")),
    Event("taper-tantrum-2013", _d("2013-05-22"), "Taper Tantrum (QE azaltımı korkusu)",
          "Fed Başkanı Bernanke, tahvil alımlarının (QE) yakında azaltılabileceğini ima etti. ABD 10 yıllık "
          "faizi sonraki aylarda sert yükseldi. Ucuz dolara alışmış gelişmekte olan piyasalardan, özellikle "
          "Türkiye gibi cari açık veren ülkelerden, hızlı para çıkışı oldu.",
          ("Fed", "gelişmekte olan piyasalar"), ("US10Y", "USDTRY", "BIST100", "GOLD")),
    Event("cin-devaluasyonu-2015", _d("2015-08-24"), "Çin devalüasyonu ve küresel satış",
          "Çin'in yuanı beklenmedik şekilde devalüe etmesi (11 Ağustos), Çin ekonomisinin sanılandan "
          "zayıf olduğu korkusunu doğurdu. 24 Ağustos'ta Şanghay borsası %8'den fazla düştü, ABD "
          "borsaları açılışta sert çöktü. Emtia fiyatları çok yıllık diplere indi.",
          ("Çin", "devalüasyon"), ("SHANGHAI", "SP500", "VIX", "BRENT", "COPPER")),
    Event("brexit-2016", _d("2016-06-24"), "Brexit referandumu",
          "Birleşik Krallık beklentilerin aksine AB'den ayrılma yönünde oy verdi. Sterlin onlarca yılın "
          "en büyük günlük düşüşünü yaşadı, Avrupa borsaları çöktü, yatırımcılar altına ve yene kaçtı.",
          ("Avrupa", "siyaset"), ("DAX", "SP500", "GOLD", "USDJPY", "VIX")),
    Event("volmageddon-2018", _d("2018-02-05"), "Volmageddon",
          "Uzun süredir çok sakin seyreden piyasada VIX bir günde %115 yükseldi. Bu, tarihinin rekoru. "
          "Düşük oynaklığa bahis oynayan kaldıraçlı ürünler bir gecede neredeyse sıfırlandı. "
          "Sakin piyasada biriken kaldıracın tehlikesine klasik bir örnek.",
          ("oynaklık", "kaldıraç"), ("VIX", "SP500")),
    Event("tl-krizi-2018", _d("2018-08-10"), "2018 TL krizi",
          "ABD ile yaşanan diplomatik gerilim (rahip Brunson davası) ve ABD'nin Türk çeliğine ek gümrük "
          "vergisi koymasıyla TL bir günde çöktü. Zaten yüksek enflasyon, dolar borcu ve faiz artırmama "
          "kararlılığı zemini hazırlamıştı. Eylül'de TCMB'nin sert faiz artırımıyla kur dengelendi.",
          ("Türkiye", "kur", "kriz"), ("USDTRY", "BIST100", "BIST100USD")),
    Event("covid-2020", _d("2020-03-16"), "Covid çöküşü",
          "Pandeminin küresel ekonomiyi durduracağı anlaşılınca tüm varlıklar aynı anda satıldı. "
          "Nakit dolara kaçış yaşandı, altın ve Bitcoin bile düştü. Fed pazar günü faizi sıfıra indirdi, "
          "ama 16 Mart'ta S&P 500 %12 düştü. Sonraki devasa parasal genişleme tarihi bir yükselişi başlattı.",
          ("pandemi", "çöküş", "likidite"), ("SP500", "VIX", "BTC", "BRENT", "GOLD", "US10Y")),
    Event("negatif-petrol-2020", _d("2020-04-21"), "Negatif petrol fiyatı",
          "Talep çöktüğü ve depolama alanları dolduğu için ABD ham petrolü (WTI) vadeli kontratı tarihte ilk "
          "kez negatife düştü (−37 dolar). Kontrat sahipleri petrolü teslim almamak için para ödedi. "
          "Ertesi gün Brent de %24 çöktü.",
          ("emtia", "petrol"), ("BRENT", "NATGAS")),
    Event("kkm-2021", _d("2021-12-21"), "Kur Korumalı Mevduat (KKM)",
          "Faiz indirimleriyle dolar/TL 18'in üzerine çıkmıştı. 20 Aralık akşamı açıklanan KKM, TL "
          "mevduatın kur farkını devletin karşılamasını öngörüyordu. Kur bir gecede yaklaşık %25 geriledi. "
          "Dolar/TL'nin tarihteki en büyük günlük düşüşü.",
          ("Türkiye", "kur", "politika"), ("USDTRY", "BIST100", "BIST100USD")),
    Event("luna-2022", _d("2022-05-09"), "Terra/LUNA çöküşü",
          "Algoritmik stablecoin UST dolara sabitini kaybetti. Onu destekleyen LUNA token'ı günler içinde "
          "neredeyse sıfıra indi ve yaklaşık 40 milyar dolar buharlaştı. Kriptoda bulaşma zinciri başladı: "
          "Celsius, Three Arrows Capital ve sonunda FTX.",
          ("kripto", "stablecoin", "çöküş"), ("BTC", "ETH", "STABLES")),
    Event("ftx-2022", _d("2022-11-09"), "FTX çöküşü",
          "Dünyanın en büyük kripto borsalarından FTX'in müşteri paralarını kardeş şirketi Alameda'ya "
          "aktardığı ortaya çıktı. Binance'in satın alma teklifini geri çekmesiyle borsa iki gün içinde "
          "iflas etti. Bitcoin bu ayıda dibini gördü.",
          ("kripto", "borsa", "dolandırıcılık"), ("BTC", "ETH")),
    Event("svb-2023", _d("2023-03-13"), "Silicon Valley Bank iflası",
          "Faiz artışlarıyla değer kaybeden tahvil portföyü yüzünden mevduat kaçışı yaşayan SVB, 48 saatte "
          "batarak ABD tarihinin en büyük ikinci banka iflası oldu. Piyasa Fed'in faiz artırımlarını "
          "durduracağını fiyatladı. ABD 2 yıllık faizi 1987'den beri görülmemiş hızda düştü.",
          ("banka", "ABD", "faiz"), ("US2Y", "SP500", "GOLD", "BTC", "VIX")),
    Event("yen-carry-2024", _d("2024-08-05"), "Yen carry trade çözülmesi",
          "Japonya Merkez Bankası faiz artırdı, ardından ABD istihdam verisi zayıf geldi. Ucuz yenle "
          "borçlanıp başka varlıklara yatırım yapan (carry trade) pozisyonlar hızla kapatıldı. Yen sert "
          "değer kazandı. Nikkei %12,4 düşerek 1987'den beri en kötü gününü yaşadı, VIX gün içinde 65'i gördü.",
          ("Japonya", "kaldıraç", "kur"), ("NIKKEI", "USDJPY", "VIX", "BTC", "SP500")),
    Event("gumruk-tarifeleri-2025", _d("2025-04-04"), "ABD gümrük tarifeleri şoku",
          "ABD'nin 2 Nisan'da neredeyse tüm ticaret ortaklarına geniş kapsamlı gümrük vergileri açıklaması "
          "iki günde hisselerde 2020'den beri en sert düşüşü getirdi. 9 Nisan'da tarifelerin 90 gün "
          "ertelenmesiyle Nasdaq tek günde %12 yükseldi.",
          ("ticaret", "ABD", "politika"), ("SP500", "NASDAQ", "VIX", "BRENT", "US10Y", "DXY")),
]

EVENT_BY_SLUG = {e.slug: e for e in EVENTS}
