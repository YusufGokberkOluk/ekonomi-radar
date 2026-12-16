import Link from "next/link";
import { Suspense } from "react";
import { Sparkline } from "@/components/charts";
import {
  HeroNews, LatestList, NewsCard, NewsRow, StoryCard, StoryHero, type Market,
} from "@/components/news";
import { ErrorCard, SectionTitle, Skeleton, ToneBadge, ChangeText } from "@/components/ui";
import {
  tryApi, type BigPicture, type Calendar, type Genesis, type NewsItem, type NewsList, type OverviewItem,
  type Series, type Story,
} from "@/lib/api";
import { SHORT_NAME, formatChange, formatDate, formatNumber, formatValue } from "@/lib/format";
import { requestNow } from "@/lib/time";

/*
 * Ana sayfa bir gazete ön sayfası gibi kurulur:
 *  1. Manşet (olağanüstü bir piyasa hareketi varsa Radar analizi, yoksa günün fotoğraflı haberi) + son dakika
 *  2. Öne çıkanlar (fotoğraflı kartlar)
 *  3. Radar analizleri: sıra dışı hareketlerden otomatik yazılan haberler
 *  4. Gündem (haber satırları) + yan sütun (piyasalar, büyük resim, ajanda, kripto)
 * Her haberin altında, haberde geçen piyasaların o anki durumu ve nadirliği yer alır.
 */
export default function Home() {
  return (
    <Suspense fallback={<FrontSkeleton />}>
      <FrontPage />
    </Suspense>
  );
}

function FrontSkeleton() {
  return (
    <div className="grid gap-8 lg:grid-cols-12">
      <Skeleton h={460} className="lg:col-span-8" />
      <Skeleton h={460} className="lg:col-span-4" />
    </div>
  );
}

/** Aynı kaynaktan art arda haber gelmesin diye kaynaklar arasında sırayla seç. */
function roundRobin(items: NewsItem[], n: number): NewsItem[] {
  const bySource = new Map<string, NewsItem[]>();
  for (const it of items) bySource.set(it.source, [...(bySource.get(it.source) ?? []), it]);
  const queues = [...bySource.values()];
  const out: NewsItem[] = [];
  while (out.length < n && queues.some((q) => q.length)) {
    for (const q of queues) {
      const next = q.shift();
      if (next) out.push(next);
      if (out.length >= n) break;
    }
  }
  return out;
}

async function FrontPage() {
  const [news, stories, overview] = await Promise.all([
    tryApi<NewsList>("/api/news?limit=150"),
    tryApi<Story[]>("/api/stories"),
    tryApi<OverviewItem[]>("/api/overview"),
  ]);
  const now = await requestNow();
  if (news.error && overview.error) return <ErrorCard message={news.error.message} />;

  const all = news.data?.items ?? [];
  const market: Market = new Map((overview.data ?? []).map((i) => [i.code, i]));
  const storyList = stories.data ?? [];
  const used = new Set<number>();
  const take = (list: NewsItem[]) => { list.forEach((i) => used.add(i.id)); return list; };

  const withImage = all.filter((i) => i.image);
  // Manşet ve öne çıkanlar piyasa haberlerinden: haberde bir piyasa geçiyorsa (etiketli) önce o.
  // Son 12 saatte etiketli fotoğraflı haber yoksa en yeni fotoğraflı haber.
  const recent = (i: NewsItem) => now - Date.parse(`${i.published_at}Z`) < 12 * 3600e3;
  const marketNews = withImage.filter((i) => i.tags.length > 0);
  const leadStory = storyList[0]?.level === "asiri" ? storyList[0] : null;
  const heroNews = leadStory ? null : take([marketNews.find(recent) ?? withImage[0]].filter(Boolean) as NewsItem[])[0] ?? null;
  const latest = all.slice(0, 9);
  const featured = take(roundRobin([
    ...marketNews.filter((i) => !used.has(i.id) && recent(i)),
    ...withImage.filter((i) => !used.has(i.id) && !(marketNews.includes(i) && recent(i))),
  ], 4));
  const otherStories = leadStory ? storyList.slice(1) : storyList;
  // Gündem: piyasa bağlamı olan (etiketli) haberler önce, sonra diğerleri
  const rest = all.filter((i) => !used.has(i.id) && i.category !== "kripto");
  const agenda = take([...rest.filter((i) => i.tags.length), ...rest.filter((i) => !i.tags.length)].slice(0, 10)
    .sort((a, b) => b.published_at.localeCompare(a.published_at)));
  const crypto = all.filter((i) => !used.has(i.id) && i.category === "kripto").slice(0, 7);

  return (
    <div className="space-y-10">
      {/* 1. Manşet + son dakika */}
      <section className="grid gap-8 lg:grid-cols-12">
        <div className="lg:col-span-8">
          {leadStory ? <StoryHero story={leadStory} /> : heroNews ? <HeroNews item={heroNews} now={now} market={market} /> : (
            <p className="text-muted">Henüz haber yok.</p>
          )}
        </div>
        <aside className="lg:col-span-4 lg:border-l lg:border-line lg:pl-6">
          <h2 className="flex items-center gap-2 border-t-2 border-ink pt-2 text-xl font-bold">
            <span className="inline-block h-2 w-2 animate-pulse rounded-full" style={{ background: "var(--down)" }} aria-hidden />
            Son dakika
          </h2>
          <LatestList items={latest} now={now} />
          <Link href="/gundem" className="mt-2 inline-block text-sm font-semibold text-accent hover:underline">Tüm haberler →</Link>
        </aside>
      </section>

      {/* 2. Öne çıkanlar */}
      {featured.length ? (
        <section>
          <SectionTitle>Öne çıkanlar</SectionTitle>
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
            {featured.map((it) => <NewsCard key={it.id} item={it} now={now} market={market} />)}
          </div>
        </section>
      ) : null}

      {/* 3. Radar analizleri */}
      <section className="-mx-4 bg-surface-2 px-4 py-6 md:rounded-xl">
        <SectionTitle
          sub="Sıra dışı piyasa hareketleri, tarihteki benzerleriyle. Metinler verilerden otomatik yazılır."
          action={<Link href="/analiz" className="font-semibold text-accent hover:underline">Tümü →</Link>}
        >
          Radar analiz
        </SectionTitle>
        {otherStories.length ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {otherStories.slice(0, 6).map((s) => <StoryCard key={s.slug} story={s} />)}
          </div>
        ) : (
          <p className="text-sm text-muted">
            Şu an hiçbir piyasada olağan dışı bir hareket yok. Sıra dışı bir hareket olduğunda burada analiz haberi çıkar.
          </p>
        )}
      </section>

      {/* 4. Gündem + yan sütun */}
      <div className="grid gap-10 lg:grid-cols-12">
        <section className="lg:col-span-8">
          <SectionTitle action={<Link href="/gundem" className="font-semibold text-accent hover:underline">Tümü →</Link>}>
            Gündem
          </SectionTitle>
          {agenda.length ? agenda.map((it) => <NewsRow key={it.id} item={it} now={now} market={market} />) : (
            <p className="text-sm text-muted">Haber akışlarına şu an ulaşılamıyor.</p>
          )}
        </section>
        <aside className="space-y-10 lg:col-span-4">
          <Suspense fallback={<Skeleton h={320} />}>
            <MarketsBox market={market} />
          </Suspense>
          <Suspense fallback={<Skeleton h={300} />}>
            <MoodBox />
          </Suspense>
          {crypto.length ? (
            <section>
              <SectionTitle action={<Link href="/gundem?k=kripto" className="font-semibold text-accent hover:underline">Tümü →</Link>}>
                Kripto gündemi
              </SectionTitle>
              <LatestList items={crypto} now={now} />
            </section>
          ) : null}
          <Suspense fallback={<Skeleton h={200} />}>
            <AgendaBox />
          </Suspense>
          <Suspense fallback={<Skeleton h={160} />}>
            <SatoshiBox />
          </Suspense>
        </aside>
      </div>
    </div>
  );
}

const SIDEBAR_CODES = ["BIST100", "USDTRY", "GOLD", "BRENT", "BTC", "SP500", "US10Y"];

async function MarketsBox({ market }: { market: Market }) {
  const items = SIDEBAR_CODES.map((c) => market.get(c)).filter((x): x is OverviewItem => !!x);
  const series = await Promise.all(items.map((it) => {
    const start = new Date(`${it.last_date}T00:00:00Z`);
    start.setUTCDate(start.getUTCDate() - 90);
    return tryApi<Series>(`/api/indicators/${it.code}/series?start=${start.toISOString().slice(0, 10)}`);
  }));
  return (
    <section>
      <SectionTitle action={<Link href="/gostergeler" className="font-semibold text-accent hover:underline">Tümü →</Link>}>
        Piyasalar
      </SectionTitle>
      <table className="w-full text-sm">
        <caption className="sr-only">Başlıca piyasalar: son değer, günlük değişim ve son 3 ay</caption>
        <tbody>
          {items.map((it, i) => {
            const daily = it.moves.find((m) => m.horizon === "1G");
            const pts = (series[i].data?.points ?? []).map((p) => [p.date, p.value] as [string, number]);
            return (
              <tr key={it.code} className="border-b border-line last:border-0">
                <td className="py-2">
                  <Link href={`/gosterge/${it.code}`} className="font-semibold hover:underline">{SHORT_NAME[it.code]}</Link>
                  <div className="text-xs text-muted">{formatDate(it.last_date)}</div>
                </td>
                <td className="py-2 text-right">
                  <div className="tabular">{formatValue(it.last_value, it.unit)}</div>
                  {daily ? <div className="text-xs"><ChangeText text={formatChange(daily.change, daily.unit)} value={daily.change} /></div> : null}
                </td>
                <td className="w-24 py-2 pl-3"><Sparkline points={pts} width={90} height={30} label={`${it.name}, son 3 ay`} /></td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}

async function MoodBox() {
  const { data } = await tryApi<BigPicture>("/api/big-picture");
  if (!data) return null;
  return (
    <section>
      <SectionTitle sub={data.overall}>Piyasanın havası</SectionTitle>
      <ul className="space-y-3">
        {data.pillars.map((p) => (
          <li key={p.key} className="flex items-start justify-between gap-3 border-b border-line pb-3 last:border-0">
            <div>
              <div className="text-xs text-muted">{p.title}</div>
              <div className="serif font-semibold leading-snug">{p.status}</div>
            </div>
            <ToneBadge tone={p.tone} />
          </li>
        ))}
      </ul>
    </section>
  );
}

const KIND = { merkez_bankasi: "Faiz kararı", veri: "Veri" } as const;

async function AgendaBox() {
  const { data } = await tryApi<Calendar>("/api/calendar?days=45");
  if (!data || !data.events.length) return null;
  return (
    <section>
      <SectionTitle>Ajanda</SectionTitle>
      <ul className="space-y-3">
        {data.events.slice(0, 5).map((e, i) => {
          const d = new Date(`${e.date}T00:00:00Z`);
          return (
            <li key={`${e.date}-${e.code}-${i}`} className="flex gap-3">
              <div className="w-12 shrink-0 rounded-md border border-line text-center">
                <div className="serif text-lg font-bold leading-tight">{d.getUTCDate()}</div>
                <div className="text-[0.65rem] uppercase text-muted">
                  {d.toLocaleDateString("tr-TR", { month: "short", timeZone: "UTC" })}
                </div>
              </div>
              <div className="text-sm">
                <div className="font-semibold">{e.title}</div>
                <div className="text-xs text-muted">{e.country} · {KIND[e.kind]}</div>
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

async function SatoshiBox() {
  const { data } = await tryApi<Genesis>("/api/onchain/genesis");
  if (!data) return null;
  return (
    <section>
      <SectionTitle>Satoshi&apos;nin cüzdanı</SectionTitle>
      <Link href="/zincir" className="block rounded-lg p-4 text-white news-placeholder hover:opacity-95">
        <div className="kicker !text-white/80">Bitcoin genesis adresi</div>
        <div className="serif mt-1 text-xl font-bold">{data.satoshi_moved ? "Adresten çıkış var!" : "2009'dan beri hiç çıkış yok"}</div>
        <div className="mt-2 text-sm text-white/80">
          Bakiye {formatNumber(data.balance_btc, 2)} BTC · {formatNumber(data.tx_count, 0)} işlem
        </div>
      </Link>
    </section>
  );
}
