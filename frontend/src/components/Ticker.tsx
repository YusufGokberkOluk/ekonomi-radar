/**
 * Piyasa bandı: sayfanın üstünde, başlıca piyasaların son değeri ve günlük değişimi.
 * Güncellenemeyen (bağlantı hatası) göstergeler soluk ve tarihli gösterilir.
 */

import Link from "next/link";
import { tryApi, type OverviewItem } from "@/lib/api";
import { SHORT_NAME, formatChange, formatDate, formatValue, todayLong } from "@/lib/format";
import { ChangeText } from "./ui";
import { requestNow } from "@/lib/time";

const CODES = ["BIST100", "USDTRY", "EURUSD", "GOLD", "BRENT", "BTC", "ETH", "SP500", "NASDAQ", "DAX", "US10Y", "VIX"];
const STALE_DAYS = 4;

export default async function Ticker() {
  const { data } = await tryApi<OverviewItem[]>("/api/overview");
  const now = await requestNow();
  const date = <span className="shrink-0 font-medium capitalize">{todayLong(now)}</span>;
  if (!data) {
    return <div className="flex gap-6 text-xs text-muted">{date}<span>Piyasa verisine ulaşılamadı.</span></div>;
  }
  const byCode = new Map(data.map((i) => [i.code, i]));
  const items = CODES.map((c) => byCode.get(c)).filter((x): x is OverviewItem => !!x);
  const failed = data.filter((i) => i.last_error).length;
  return (
    <div className="no-scrollbar flex items-center gap-6 overflow-x-auto whitespace-nowrap text-xs">
      {date}
      {items.map((it) => {
        const daily = it.moves.find((m) => m.horizon === "1G");
        const age = it.last_date ? (now - Date.parse(`${it.last_date}T00:00:00Z`)) / 864e5 : 99;
        const stale = !!it.last_error && age > STALE_DAYS;
        return (
          <Link
            key={it.code}
            href={`/gosterge/${it.code}`}
            className={`flex items-baseline gap-1.5 hover:underline ${stale ? "opacity-55" : ""}`}
            title={stale ? `Güncellenemedi, son veri ${formatDate(it.last_date)}` : `${it.name} · ${formatDate(it.last_date)}`}
          >
            <span className="font-semibold">{SHORT_NAME[it.code] ?? it.code}</span>
            <span className="tabular">{formatValue(it.last_value, it.unit)}</span>
            {daily ? <ChangeText text={formatChange(daily.change, daily.unit)} value={daily.change} muted={stale} /> : null}
            {stale ? <span className="text-muted">({formatDate(it.last_date).replace(/ \d{4}$/, "")})</span> : null}
          </Link>
        );
      })}
      {failed ? (
        <Link href="/gostergeler" className="text-muted underline decoration-dotted" title="Bazı veri kaynaklarına şu an ulaşılamıyor">
          {failed} gösterge güncellenemedi
        </Link>
      ) : null}
    </div>
  );
}
