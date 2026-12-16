# Ekonomi Radar: arayüz

Next.js 16 (App Router, Cache Components), React 19, Tailwind CSS 4, lightweight-charts.

```powershell
npm install
npm run dev     # http://localhost:3000 (backend http://localhost:8000'de çalışıyor olmalı)
npm run lint
npm run build
```

| Ortam değişkeni | Varsayılan | Açıklama |
|---|---|---|
| `API_URL` | `http://localhost:8000` | Backend adresi. Sadece sunucuda kullanılır. |

Yapı:
- `src/app/`: sayfalar (her veri bölümü kendi `<Suspense>` sınırında)
- `src/components/LineChart.tsx`: tek istemci bileşeni (grafik)
- `src/components/indicators.tsx`, `ui.tsx`: kartlar, tablolar, rozetler
- `src/lib/api.ts`: backend istemcisi ve tipler; `src/lib/format.ts`: Türkçe biçimlendirme

Tasarım kararları: [`docs/03-arayuz.md`](../docs/03-arayuz.md)
