import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { MoverCard } from "@/components/indicators";
import { LatestList } from "@/components/news";
import LineChart from "@/components/LineChart";
import { ChangeText, ErrorCard, SectionTitle, Skeleton } from "@/components/ui";
import { tryApi, type HistoricalMoves, type Horizon, type NewsList, type OverviewItem, type Series } from "@/lib/api";
import { HORIZON_ADJ, formatChange, formatDate, formatValue } from "@/lib/format";
import { requestNow } from "@/lib/time";

const HORIZONS_BY_FREQ: Record<string, Horizon[]> = {
  gunluk: ["1G", "1H", "1A"],
  haftalik: ["1H", "1A"],
  aylik: ["1A"],
};

export default function IndicatorPage({ params, searchParams }: PageProps<"/gosterge/[code]">) {
  return (
    <Suspense fallback={<Skeleton h={500} />}>
      <Content params={params} searchParams={searchParams} />
    </Suspense>
  );
}

async function Content({
  params, searchParams,
}: { params: PageProps<"/gosterge/[code]">["params"]; searchParams: PageProps<"/gosterge/[code]">["searchParams"] }) {
  const { code } = await params;
  const sp = await searchParams;
  const c = encodeURIComponent(code.toUpperCase());

  const [analysis, series] = await Promise.all([
    tryApi<OverviewItem>(`/api/indicators/${c}/analysis`),
    tryApi<Series>(`/api/indicators/${c}/series`),
  ]);
  if (analysis.error?.status === 404) notFound();
  if (analysis.error) return <ErrorCard message={analysis.error.message} />;
  const item = analysis.data;

  const horizons = HORIZONS_BY_FREQ[item.frequency] ?? ["1A"];
  const h = (horizons as string[]).includes(String(sp.h)) ? (sp.h as Horizon) : horizons[0];
  const dir = sp.yon === "up" ? "up" : "down";

  const points: [string, number][] = series.data ? series.data.points.map((p) => [p.date, p.value]) : [];
  const recent = points.slice(-15).reverse();

  return (
    <div className="space-y-8">
      <div>
        <Link href="/gostergeler" className="text-sm text-accent hover:underline">← Göstergeler</Link>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight">{item.name}</h1>
        <p className="mt-1 max-w-3xl text-muted">{item.description}</p>
        {item.last_error ? (
          <p className="mt-2 text-xs text-muted">Son güncellemede hata: {item.last_error}</p>
        ) : null}
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-1">
          <MoverCard item={item} />
        </div>
        <section className="card p-4 lg:col-span-2">
          {series.error ? (
            <ErrorCard message={series.error.message} />
          ) : (
            <LineChart
              lines={[{ name: item.name, points }]}
              format="deger"
              unit={item.unit}
              ranges
              defaultRange={item.frequency === "gunluk" ? "1Y" : "5Y"}
              allowLog={item.unit !== "yuzde"}
              label={`${item.name} zaman serisi grafiği`}
            />
          )}
          {points.length ? (
            <details className="mt-3 text-sm">
              <summary className="cursor-pointer text-accent">Tablo görünümü (son 15 gözlem)</summary>
              <table className="mt-2 w-full">
                <thead>
                  <tr className="text-left text-xs text-muted">
                    <th className="py-1 font-medium">Tarih</th>
                    <th className="py-1 text-right font-medium">Değer</th>
                  </tr>
                </thead>
                <tbody>
                  {recent.map(([d, v]) => (
                    <tr key={d} className="border-t border-line">
                      <td className="py-1">{formatDate(d)}</td>
                      <td className="py-1 text-right tabular">{formatValue(v, item.unit)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="mt-2 text-xs text-muted">
                Toplam {points.length.toLocaleString("tr-TR")} gözlem, {formatDate(points[0][0])} tarihinden bu yana.
              </p>
            </details>
          ) : null}
        </section>
      </div>

      <section>
        <SectionTitle sub="Birbirine yakın günler tek olay sayılır. 'Sonraki 30 gün' o hareketten sonra ne olduğunu gösterir: dipten dönüş mü, devam mı?">
          Tarihin en büyük {HORIZON_ADJ[h]} {dir === "down" ? "düşüşleri" : "yükselişleri"}
        </SectionTitle>
        <div className="mb-3 flex flex-wrap gap-2 text-sm">
          {horizons.map((x) => (
            <Pill key={x} href={`?h=${x}&yon=${dir}`} active={x === h}>{HORIZON_ADJ[x]}</Pill>
          ))}
          <span className="mx-1 text-line">|</span>
          <Pill href={`?h=${h}&yon=down`} active={dir === "down"}>Düşüşler</Pill>
          <Pill href={`?h=${h}&yon=up`} active={dir === "up"}>Yükselişler</Pill>
        </div>
        <Suspense key={`${h}-${dir}`} fallback={<Skeleton h={300} />}>
          <TopMoves code={c} horizon={h} direction={dir} unit={item.unit} />
        </Suspense>
      </section>

      <section className="max-w-3xl">
        <SectionTitle sub="Son iki haftada bu piyasanın geçtiği haberler.">{item.name} haberleri</SectionTitle>
        <Suspense fallback={<Skeleton h={200} />}>
          <RelatedNews code={c} />
        </Suspense>
      </section>
    </div>
  );
}

function Pill({ href, active, children }: { href: string; active: boolean; children: React.ReactNode }) {
  return (
    <Link
      href={href}
      scroll={false}
      aria-current={active ? "page" : undefined}
      className={`rounded-full border px-3 py-1 capitalize ${
        active ? "border-ink bg-ink text-surface" : "border-line text-muted hover:text-ink"
      }`}
    >
      {children}
    </Link>
  );
}

async function TopMoves({ code, horizon, direction, unit }: { code: string; horizon: Horizon; direction: string; unit: string }) {
  const { data, error } = await tryApi<HistoricalMoves>(
    `/api/indicators/${code}/moves?horizon=${horizon}&direction=${direction}&limit=15`,
  );
  if (error) return <ErrorCard message={error.message} />;
  return (
    <div className="card overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-line text-left text-xs text-muted">
            <th className="px-3 py-2 font-medium">#</th>
            <th className="px-3 py-2 font-medium">Tarih</th>
            <th className="px-3 py-2 text-right font-medium">Değişim</th>
            <th className="px-3 py-2 text-right font-medium">Değer</th>
            <th className="px-3 py-2 text-right font-medium">Sonraki {data.forward_days} gün</th>
            <th className="px-3 py-2 font-medium"><span className="sr-only">O gün</span></th>
          </tr>
        </thead>
        <tbody>
          {data.moves.map((m, i) => (
            <tr key={m.date} className="border-b border-line last:border-0">
              <td className="px-3 py-2 text-muted tabular">{i + 1}</td>
              <td className="px-3 py-2 tabular">{formatDate(m.date)}</td>
              <td className="px-3 py-2 text-right font-medium">
                <ChangeText text={formatChange(m.change, data.unit as "%" | "bp")} value={m.change} />
              </td>
              <td className="px-3 py-2 text-right tabular">{formatValue(m.value, unit)}</td>
              <td className="px-3 py-2 text-right">
                <ChangeText text={formatChange(m.after_change, data.unit as "%" | "bp")} value={m.after_change} />
              </td>
              <td className="px-3 py-2 text-right">
                <Link href={`/tarih?d=${m.date}`} className="text-xs text-accent hover:underline">O gün ne oldu?</Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

async function RelatedNews({ code }: { code: string }) {
  const { data } = await tryApi<NewsList>(`/api/news?code=${code}&limit=10`);
  const now = await requestNow();
  if (!data?.items.length) return <p className="text-sm text-muted">Bu piyasayla ilgili güncel haber bulunamadı.</p>;
  return <LatestList items={data.items} now={now} />;
}
