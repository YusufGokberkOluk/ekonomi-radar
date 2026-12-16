import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { ErrorCard, Skeleton } from "@/components/ui";
import { tryApi, type EventInfo } from "@/lib/api";
import { formatDate } from "@/lib/format";

export const metadata: Metadata = { title: "Olaylar" };

export default function EventsPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Tarihi olaylar</h1>
        <p className="mt-1 max-w-3xl text-muted">
          Bugünkü bir hareketi anlamanın en iyi yolu, benzerlerini görmek. Her olay sayfası, o gün tüm
          göstergelerin ne yaptığını (o güne kadarki veriyle, sonrasını bilmeden) ve sonraki 30 günde ne olduğunu
          gösterir.
        </p>
      </div>
      <Suspense fallback={<Skeleton h={500} />}>
        <List />
      </Suspense>
    </div>
  );
}

async function List() {
  const { data, error } = await tryApi<EventInfo[]>("/api/events");
  if (error) return <ErrorCard message={error.message} />;
  return (
    <ol className="grid gap-4 md:grid-cols-2">
      {data.map((e) => (
        <li key={e.slug}>
          <Link href={`/olaylar/${e.slug}`} className="card block h-full p-4 hover:border-accent">
            <div className="text-xs text-muted tabular">{formatDate(e.date, true)}</div>
            <h2 className="mt-1 font-semibold">{e.title}</h2>
            <p className="mt-2 line-clamp-3 text-sm text-muted">{e.summary}</p>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {e.tags.map((t) => (
                <span key={t} className="rounded-full bg-surface-2 px-2 py-0.5 text-xs text-muted">{t}</span>
              ))}
            </div>
          </Link>
        </li>
      ))}
    </ol>
  );
}
