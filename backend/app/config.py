"""Uygulama ayarları. Değerler ortam değişkenlerinden okunur, yoksa yerel geliştirme varsayılanları kullanılır."""

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"


def _load_env_file(path: Path) -> None:
    """backend/.env varsa içindeki AD=DEĞER satırlarını ortam değişkeni yap (zaten tanımlıysa dokunma)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        if value.strip():
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file(BACKEND_DIR / ".env")


def database_url() -> str:
    """DATABASE_URL tanımlıysa onu (ör. yayında PostgreSQL), değilse yerel SQLite dosyasını kullan."""
    url = os.getenv("DATABASE_URL")
    if url:
        # Supabase/Render gibi servisler "postgres://..." ya da "postgresql://..." verir;
        # SQLAlchemy'ye psycopg (v3) sürücüsünü kullanmasını söylüyoruz.
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{(DATA_DIR / 'radar.db').as_posix()}"


CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()]
