import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { IndicatorTable } from "@/components/indicators";
import LineChart, { type ChartLine } from "@/components/LineChart";
import { ErrorCard, SectionTitle, Skeleton } from "@/components/ui";
import { tryApi, type ChartSeries, type EventDetail } from "@/lib/api";
import { formatChange, formatDate, formatNumber } from "@/lib/format";

export default function EventPage({ params }: PageProps<"/olaylar/[slug]">) {
  return (
    <Suspense fallback={<Skeleton h={600} />}>
      <Content params={params} />
    </Suspense>
  );
}

function toLines(series: ChartSeries[]): ChartLine[] {
  return series.map((s) => ({ name: s.name, points: s.points.map((p) => [p.date, p.value] as [string, number]) }));
}

/** Olay gününden sonraki ilk gözlemin değeri (tablo görünümü için). */
function valueAfter(s: ChartSeries, iso: string, days: number): number | null {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  const target = d.toISOString().slice(0, 10);
  const before = s.points.filter((p) => p.date <= target);
  return before.length ? before[before.length - 1].value : null;
}

async function Content({ params }: { params: PageProps<"/olaylar/[slug]">["params"] }) {
  const { slug } = await params;
  const { data, error } = await tryApi<EventDetail>(`/api/events/${encodeURIComponent(slug)}`);
  if (error?.status === 404) notFound();
  if (error) return <ErrorCard message={error.message} />;
  const { event, snapshot, chart } = data;

  const indexed = chart.filter((s) => s.mode === "endeks");
  const bp = chart.filter((s) => s.mode === "bp");
  const moved = snapshot.filter((s) => s.moves.length);
  const marker = { date: event.date, text: "Olay" };
  const offsets = [0, 7, 30, 60];

  return (
    <div className="space-y-8">
      <div>
        <Link href="/olaylar" className="text-sm text-accent hover:underline">← Olaylar</Link>
        <div className="mt-1 text-sm text-muted tabular">{formatDate(event.date, true)}</div>
        <h1 className="text-2xl font-semibold tracking-tight">{event.title}</h1>
        <p className="mt-2 max-w-3xl leading-relaxed">{event.summary}</p>
      </div>

      {chart.length ? (
        <section>
          <SectionTitle sub="Olaydan 30 gün öncesinden 60 gün sonrasına. Farklı birimdeki göstergeler kıyaslanabilsin diye olay öncesindeki son değer = 100 alındı; ok işareti olay gününü gösterir.">
            Olay etrafında piyasalar
          </SectionTitle>
          <div className="grid gap-4 lg:grid-cols-3">
            {indexed.length ? (
              <div className={`card p-4 ${bp.length ? "lg:col-span-2" : "lg:col-span-3"}`}>
                <LineChart
                  lines={toLines(indexed)}
                  format="endeks"
                  marker={marker}
                  label={`${event.title} öncesi ve sonrası, endekslenmiş fiyatlar`}
                />
              </div>
            ) : null}
            {bp.length ? (
              <div className="card p-4">
                <p className="mb-2 text-sm text-muted">
                  <span className="font-medium text-ink">{bp.map((s) => s.name).join(", ")}</span>: faizler ayrı
                  çizildi, olay öncesine göre baz puan değişim.
                </p>
                <LineChart
                  lines={toLines(bp)}
                  format="bp"
                  height={280}
                  marker={marker}
                  label={`${event.title} öncesi ve sonrası, faiz değişimleri`}
                />
              </div>
            ) : null}
          </div>
          <details className="mt-3 text-sm">
            <summary className="cursor-pointer text-accent">Tablo görünümü</summary>
            <div className="card mt-2 overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr className="border-b border-line text-left text-xs text-muted">
                    <th className="px-3 py-2 font-medium">Gösterge</th>
                    {offsets.map((o) => (
                      <th key={o} className="px-3 py-2 text-right font-medium">{o === 0 ? "Olay günü" : `+${o} gün`}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {chart.map((s) => (
                    <tr key={s.code} className="border-b border-line last:border-0">
                      <td className="px-3 py-2">{s.name}</td>
                      {offsets.map((o) => {
                        const v = valueAfter(s, event.date, o);
                        return (
                          <td key={o} className="px-3 py-2 text-right tabular">
                            {v === null ? "—" : s.mode === "bp" ? formatChange(v, "bp") : formatChange(v - 100, "%")}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="px-3 py-2 text-xs text-muted">Olay öncesindeki son kapanışa göre değişim.</p>
            </div>
          </details>
        </section>
      ) : null}

      <section>
        <SectionTitle
          sub={`O gün her gösterge, sadece o güne kadarki veriyle değerlendirildi. ${formatNumber(moved.length, 0)} göstergenin o tarihte verisi var.`}
        >
          O gün tüm göstergeler
        </SectionTitle>
        {moved.length ? (
          <IndicatorTable items={moved} showAfter />
        ) : (
          <p className="text-sm text-muted">Bu tarih için veri yok.</p>
        )}
      </section>
    </div>
  );
}
