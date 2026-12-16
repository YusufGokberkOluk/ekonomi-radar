import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { NewsCard, type Market } from "@/components/news";
import { ErrorCard, Skeleton } from "@/components/ui";
import { tryApi, type NewsList, type OverviewItem } from "@/lib/api";
import { NEWS_CATEGORY_LABEL } from "@/lib/format";
import { requestNow } from "@/lib/time";

export const metadata: Metadata = { title: "Gündem" };

const TABS = ["", "ekonomi", "borsa", "doviz", "emtia", "faiz", "kripto", "piyasalar"];

export default function AgendaPage({ searchParams }: PageProps<"/gundem">) {
  return (
    <div>
      <h1 className="text-3xl font-bold tracking-tight">Gündem</h1>
      <p className="mt-1 text-muted">
        Ekonomi basınından son haberler. Haberde geçen piyasaların o anki durumu başlığın altında: rakama tıklayınca
        o hareketin tarihteki yeri açılır.
      </p>
      <Suspense fallback={<Skeleton h={600} className="mt-6" />}>
        <Content searchParams={searchParams} />
      </Suspense>
    </div>
  );
}

async function Content({ searchParams }: { searchParams: PageProps<"/gundem">["searchParams"] }) {
  const sp = await searchParams;
  const k = typeof sp.k === "string" && TABS.includes(sp.k) ? sp.k : "";
  const [news, overview] = await Promise.all([
    tryApi<NewsList>(`/api/news?limit=90${k ? `&category=${k}` : ""}`),
    tryApi<OverviewItem[]>("/api/overview"),
  ]);
  const now = await requestNow();
  const market: Market = new Map((overview.data ?? []).map((i) => [i.code, i]));
  return (
    <>
      <nav className="no-scrollbar mt-5 flex gap-1 overflow-x-auto border-b border-line" aria-label="Kategoriler">
        {TABS.map((t) => (
          <Link
            key={t || "tumu"}
            href={t ? `/gundem?k=${t}` : "/gundem"}
            aria-current={t === k ? "page" : undefined}
            className={`shrink-0 border-b-2 px-3 py-2 text-sm font-semibold ${
              t === k ? "border-accent text-ink" : "border-transparent text-muted hover:text-ink"
            }`}
          >
            {t ? NEWS_CATEGORY_LABEL[t] : "Tümü"}
          </Link>
        ))}
      </nav>
      {news.error ? <div className="mt-6"><ErrorCard message={news.error.message} /></div> : (
        <div className="mt-6 grid gap-x-6 gap-y-8 sm:grid-cols-2 lg:grid-cols-3">
          {news.data.items.map((it) => (
            <div key={it.id} className="border-b border-line pb-6">
              <NewsCard item={it} now={now} market={market} showSummary />
            </div>
          ))}
          {!news.data.items.length ? <p className="text-muted">Bu kategoride haber yok.</p> : null}
        </div>
      )}
    </>
  );
}
