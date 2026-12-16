"""Veri kalitesi.

Ücretsiz kaynaklarda arada bozuk veri noktaları olur (ör. bir günlüğüne saçma bir
fiyat). Bunları otomatik silmek tehlikeli: 12 Mart 2020'de S&P 500 gerçekten -%9,5
düştü ve ertesi gün +%9,3 toparlandı; otomatik bir kural bunu da "hata" sanıyor.

Bu yüzden iki adımlı bir yaklaşım kullanıyoruz:
1. `python -m app.data_quality` şüpheli noktaları raporlar (sert sıçrama + ertesi gün geri dönüş).
2. İnsan inceler; gerçekten hatalı olanlar gerekçesiyle BAD_POINTS listesine eklenir.
   Veri çekme betiği bu noktaları hiç yazmaz ve veritabanında varsa siler.
"""

import datetime as dt

import numpy as np
import pandas as pd

# kod -> {tarih: gerekçe}
BAD_POINTS: dict[str, dict[dt.date, str]] = {
    "USDJPY": {
        # FRED DEXJPUS (FED resmi kur) ile karşılaştırılarak doğrulandı.
        dt.date(2008, 4, 8): "Yahoo 108.18, FRED 102.55. 102.4 -> 108.2 -> 101.8 sıçrama.",
        dt.date(2008, 10, 8): "Yahoo 110.09, FRED 99.73. 101.5 -> 110.1 -> 99.5 sıçrama.",
        dt.date(2008, 12, 8): "Yahoo hatası: 92.8 -> 109.2 -> 92.3. Yen o gün %17 oynamadı.",
    },
    "EURUSD": {
        # FRED DEXUSEU ile karşılaştırılarak doğrulandı. USD/JPY hatalarıyla aynı günler:
        # Yahoo'nun 2008 kur verisinde ayın 8'ine düşen günlerde sistematik bir hata var.
        dt.date(2008, 1, 8): "Yahoo 1.5571, FRED 1.4717.",
        dt.date(2008, 2, 8): "Yahoo 1.5571, FRED 1.4505.",
        dt.date(2008, 9, 8): "Yahoo 1.5050, FRED 1.4126.",
        dt.date(2008, 10, 8): "Yahoo 1.4957, FRED 1.3680.",
        dt.date(2008, 12, 8): "Yahoo 1.4918, FRED 1.2942.",
    },
    "SP500": {
        # İkinci kaynak yok; bilinen bir olay yok, tek günlük sıçrayıp geri dönüş.
        dt.date(1935, 4, 16): "9.13 -> 8.22 -> 9.01. 1935 yükseliş döneminde bilinen -%10 gün yok.",
    },
    "NASDAQ": {
        dt.date(1984, 12, 10): "239.3 -> 250.2 -> 238.8. Sakin dönemde bilinen +%4,6 gün yok.",
    },
}


# İncelenip GERÇEK olduğu doğrulanan hareketler; raporda tekrar gösterilmez.
CONFIRMED_REAL: dict[str, dict[dt.date, str]] = {
    "SP500": {
        dt.date(1929, 10, 29): "Kara Salı (1929 çöküşü), ertesi gün sert tepki yükselişi.",
        dt.date(2020, 3, 12): "Covid çöküşü: gerçek -%9,5 düşüş, ertesi gün +%9,3 toparlanma.",
    },
    "NASDAQ": {
        dt.date(2020, 3, 12): "Covid çöküşü (S&P 500 ile aynı gün).",
    },
    "USDTRY": {
        dt.date(2014, 1, 29): "TCMB'nin gece yarısı acil faiz artırımı; TL sert değerlendi, sonra geri verdi.",
    },
    "NATGAS": {
        dt.date(2018, 11, 14): "Doğalgaz kısa sıkışması: tek günde +%18, ertesi gün geri verdi.",
        dt.date(2022, 1, 27): "Şubat kontratının vade sonu sıkışması (+%46). Sürekli seri ertesi gün "
                              "Mart kontratına geçti; vadeli serilerin bilinen 'kontrat geçişi' etkisi.",
    },
    "VIX": {
        dt.date(2011, 8, 8): "ABD kredi notunun düşürülmesi; VIX 48'e fırladı, ertesi gün geriledi.",
    },
}


def drop_bad_points(code: str, rows: list[tuple[dt.date, float]]) -> list[tuple[dt.date, float]]:
    bad = BAD_POINTS.get(code)
    if not bad:
        return rows
    return [(day, value) for day, value in rows if day not in bad]


def find_suspects(values: pd.Series, z_threshold: float = 6.0, back_ratio: float = 0.25) -> list[dict]:
    """Sert sıçrayıp ertesi gün önceki seviyesine dönen noktaları bul.

    z:    günlük log getirinin, önceki 250 günün standart sapmasına oranı.
    geri: |ertesi gün - önceki gün| / |sıçrama|. 0'a yakınsa fiyat sanki o gün hiç
          olmamış gibi eski yerine dönmüş demektir. (İlk sürüm "ertesi günkü hareket
          sıçramayı tam siler mi" diye bakıyordu; fiyat eski seviyenin biraz altına
          inince 2008-10-08 USD/JPY hatasını kaçırdı.)
    Bulunanlar HATA DEĞİL, sadece incelenmesi gereken adaylardır.
    """
    values = values[values > 0]
    if len(values) < 70:
        return []
    log_ret = np.log(values).diff()
    sigma = log_ret.rolling(250, min_periods=60).std().shift(1)
    z = (log_ret / sigma).abs()
    prev, nxt = values.shift(1), values.shift(-1)
    back = (nxt - prev).abs() / (values - prev).abs()
    mask = ((z > z_threshold) & (back < back_ratio)).fillna(False)

    suspects = []
    for day in values.index[mask.to_numpy()]:
        i = values.index.get_loc(day)
        suspects.append(
            {
                "date": day,
                "z": float(z[day]),
                "before": float(values.iloc[i - 1]),
                "value": float(values.iloc[i]),
                "after": float(values.iloc[i + 1]),
            }
        )
    return suspects


def main() -> None:
    from sqlalchemy import select

    from .db import SessionLocal, init_db
    from .models import Indicator, Observation

    init_db()
    print("Şüpheli veri noktaları (sert sıçrama + ertesi gün geri dönüş):")
    found = 0
    with SessionLocal() as session:
        for ind in session.scalars(select(Indicator).order_by(Indicator.id)):
            if ind.unit == "yuzde":  # faizler ve oranlar: oran bazlı (log) test uygun değil
                continue
            rows = session.execute(
                select(Observation.date, Observation.value)
                .where(Observation.indicator_id == ind.id)
                .order_by(Observation.date)
            ).all()
            series = pd.Series([r.value for r in rows], index=[r.date for r in rows], dtype=float)
            for s in find_suspects(series):
                if s["date"] in CONFIRMED_REAL.get(ind.code, {}):
                    continue
                found += 1
                print(
                    f"  {ind.code:<8} {s['date']}  z={s['z']:.1f}  "
                    f"{s['before']:.4g} -> {s['value']:.4g} -> {s['after']:.4g}"
                )
    if not found:
        print("  (yok)")
    print("Gerçekten hatalı olanları gerekçesiyle app/data_quality.py içindeki BAD_POINTS'e ekleyin.")


if __name__ == "__main__":
    main()
