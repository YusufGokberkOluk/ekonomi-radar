import type { Metadata } from "next";
import { Suspense } from "react";
import { IndicatorTable } from "@/components/indicators";
import { ErrorCard, Skeleton } from "@/components/ui";
import { tryApi, type Snapshot } from "@/lib/api";
import { formatDate } from "@/lib/format";

export const metadata: Metadata = { title: "Tarihte bir gün" };

const EXAMPLES = [
  { d: "2008-09-29", label: "TARP reddi (2008)" },
  { d: "2020-03-16", label: "Covid paniği (2020)" },
  { d: "2018-08-10", label: "TL krizi (2018)" },
  { d: "2022-11-09", label: "FTX çöküşü (2022)" },
];

export default function DayPage({ searchParams }: PageProps<"/tarih">) {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Tarihte bir gün</h1>
        <p className="mt-1 max-w-3xl text-muted">
          Herhangi bir tarih seçin: o gün her gösterge ne yaptı, ne kadar sıra dışıydı ve sonraki 30 günde ne oldu.
          Analiz sadece o güne kadarki veriyi kullanır, yani o gün bakan birinin göreceği tabloyu gösterir.
        </p>
      </div>
      <Suspense fallback={<Skeleton h={80} />}>
        <DayForm searchParams={searchParams} />
      </Suspense>
      <Suspense fallback={<Skeleton h={500} />}>
        <DayResult searchParams={searchParams} />
      </Suspense>
    </div>
  );
}

type SP = PageProps<"/tarih">["searchParams"];

function parseDay(v: unknown): string | null {
  return typeof v === "string" && /^\d{4}-\d{2}-\d{2}$/.test(v) ? v : null;
}

async function DayForm({ searchParams }: { searchParams: SP }) {
  const d = parseDay((await searchParams).d);
  return (
    <div className="card p-4">
      <form method="get" className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col text-sm">
          <span className="mb-1 text-muted">Tarih</span>
          <input
            type="date"
            name="d"
            defaultValue={d ?? ""}
            min="1928-01-01"
            required
            className="rounded-md border border-line bg-surface px-3 py-1.5 text-ink"
          />
        </label>
        <button type="submit" className="rounded-md bg-ink px-4 py-1.5 text-sm font-medium text-surface">
          Göster
        </button>
      </form>
      <div className="mt-3 flex flex-wrap gap-2 text-xs">
        <span className="text-muted">Örnekler:</span>
        {EXAMPLES.map((e) => (
          <a key={e.d} href={`/tarih?d=${e.d}`} className="text-accent hover:underline">{e.label}</a>
        ))}
      </div>
    </div>
  );
}

async function DayResult({ searchParams }: { searchParams: SP }) {
  const d = parseDay((await searchParams).d);
  if (!d) return null;
  const { data, error } = await tryApi<Snapshot>(`/api/snapshot?date=${d}`);
  if (error) return <ErrorCard message={error.message} />;
  const items = data.items.filter((i) => i.moves.length);
  return (
    <section>
      <h2 className="mb-3 text-lg font-semibold">{formatDate(data.date, true)}</h2>
      {items.length ? (
        <IndicatorTable items={items} showAfter />
      ) : (
        <p className="text-sm text-muted">Bu tarih için veri yok (hafta sonu ya da serilerin başlangıcından önce olabilir).</p>
      )}
    </section>
  );
}
