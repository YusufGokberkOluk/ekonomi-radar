"""Yapay zekâ özeti: "Bugün ne oldu?" paragrafı (Claude API).

İsteğe bağlı bir özellik. Kimlik bilgisi yoksa site özetsiz çalışır.
Kimlik bilgisi: ANTHROPIC_API_KEY ortam değişkeni ya da `ant auth login` ile giriş.

Maliyet kontrolü: Özet, verinin son tarihi başına BİR kez üretilir ve veritabanına
yazılır. Sayfa her açıldığında yeniden üretilmez.

Dürüstlük kuralı: Model sadece verilen sayıları anlatır. Haber erişimi olmadığı için
"neden" uydurmaz, eşzamanlı hareketleri ve tarihsel kıyası anlatır.
"""

import datetime as dt
import json

import anthropic
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Summary

MODEL = "claude-opus-5-5"

SYSTEM_PROMPT = """Sen bir piyasa analistisin. Sana bir ekonomi takip sitesinin hesapladığı veriler JSON olarak veriliyor. Bunlardan Türkçe, kısa bir "bugün ne oldu" özeti yaz.

Kurallar:
- Sadece verilen sayılara dayan. Haberlere erişimin yok, bu yüzden hareketlerin nedenini tahmin etme ve uydurma. Bunun yerine hangi göstergelerin birlikte hareket ettiğini ve hareketin tarihsel olarak ne kadar nadir olduğunu anlat.
- En sıra dışı 2-4 hareketle başla. "Tarihte kaç kez oldu" bilgisini kullan. Örneğin: "2017'den bu yana en büyük 10. günlük düşüş".
- Sonra "büyük resim" başlıklarından bir iki cümleyle ortamı özetle.
- En fazla iki kısa paragraf, toplam 120-180 kelime. Başlık, madde işareti ya da markdown kullanma.
- Yatırım tavsiyesi verme, al-sat önerisi yapma, gelecek tahmini yapma.
- Sayıları Türkçe biçimde yaz: ondalık için virgül kullan (%2,5)."""


def build_payload(overview: list[dict], big_picture: dict) -> dict:
    """Modele gidecek veriyi küçült: sadece dikkat çeken hareketler ve büyük resim."""
    notable = []
    for item in overview[:10]:
        moves = [
            {k: m[k] for k in ("label", "change", "unit", "z", "level", "rank", "count_all",
                               "history_start", "last_seen")}
            for m in item["moves"] if m.get("level") in ("dikkat", "sira_disi", "asiri")
        ]
        peak = item.get("recent_peak")
        if moves or peak:
            notable.append({
                "gosterge": item["name"],
                "son_tarih": item["last_date"],
                "son_deger": item["last_value"],
                "hareketler": moves,
                "son_7_gunde_sira_disi_gun": peak and {
                    k: peak[k] for k in ("date", "change", "unit", "z", "rank", "history_start")
                },
            })
    return {
        "dikkat_ceken_hareketler": notable,
        "buyuk_resim": {
            "genel": big_picture["overall"],
            "basliklar": [{"baslik": p["title"], "durum": p["status"], "veriler": p["facts"]}
                          for p in big_picture["pillars"]],
        },
    }


def generate(payload: dict, client: anthropic.Anthropic | None = None) -> str:
    client = client or anthropic.Anthropic()
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        output_config={"effort": "medium"},
        # Güvenlik sınıflandırıcısı isteği reddederse sunucu tarafında otomatik yedek modele geç
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=SYSTEM_PROMPT,
        messages=[{
            "role": "user",
            "content": "Veriler:\n" + json.dumps(payload, ensure_ascii=False, default=str),
        }],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("Model özeti üretmeyi reddetti.")
    text = "".join(b.text for b in response.content if b.type == "text").strip()
    if not text:
        raise RuntimeError("Model boş yanıt döndü.")
    return text


def get_or_create(session: Session, data_date: dt.date, payload_fn) -> dict:
    """Bu veri tarihi için özet varsa döndür, yoksa üretip kaydet."""
    existing = session.scalar(select(Summary).where(Summary.data_date == data_date))
    if existing:
        return {"available": True, "text": existing.text, "data_date": data_date,
                "model": existing.model, "created_at": existing.created_at, "reason": None}
    try:
        text = generate(payload_fn())
    except anthropic.AuthenticationError:
        return _unavailable(data_date, "Claude API kimlik bilgisi geçersiz.")
    except anthropic.APIConnectionError:
        return _unavailable(data_date, "Claude API'ye bağlanılamadı.")
    except anthropic.APIStatusError as exc:
        return _unavailable(data_date, f"Claude API hatası ({exc.status_code}).")
    except Exception as exc:  # kimlik bilgisi hiç yoksa SDK burada hata verir
        if "auth" in str(exc).lower() or "api_key" in str(exc).lower():
            return _unavailable(data_date, "Yapay zekâ özeti kapalı: Claude API kimlik bilgisi yok (ant auth login ya da ANTHROPIC_API_KEY).")
        return _unavailable(data_date, f"Özet üretilemedi: {exc}")
    row = Summary(data_date=data_date, text=text, model=MODEL,
                  created_at=dt.datetime.now(dt.timezone.utc).replace(tzinfo=None))
    session.add(row)
    session.commit()
    return {"available": True, "text": text, "data_date": data_date, "model": MODEL,
            "created_at": row.created_at, "reason": None}


def _unavailable(data_date: dt.date, reason: str) -> dict:
    return {"available": False, "text": None, "data_date": data_date, "model": None,
            "created_at": None, "reason": reason}
