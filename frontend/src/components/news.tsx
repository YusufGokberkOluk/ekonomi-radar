/**
 * Haber sitesi parçaları: manşet, kartlar, satırlar, son dakika listesi,
 * piyasa bağlamı etiketleri ve Radar analizi kartları. Hepsi sunucuda çizilir.
 */

import Link from "next/link";
import type { NewsItem, OverviewItem, Story } from "@/lib/api";
import {
  NEWS_CATEGORY_LABEL, SHORT_NAME, formatChange, formatDate, formatValue, newsClock, raritySentence, timeAgo,
} from "@/lib/format";
import { AreaChart, Sparkline } from "./charts";
import NewsImage from "./NewsImage";
import { ChangeText, LevelBadge } from "./ui";

export type Market = Map<string, OverviewItem>;

export function Kicker({ children }: { children: React.ReactNode }) {
  return <span className="kicker">{children}</span>;
}

function Meta({ item, now }: { item: NewsItem; now: number }) {
  return (
    <div className="flex flex-wrap items-center gap-x-2 text-xs text-muted">
      <span className="font-medium text-ink/80">{item.source_name}</span>
      <span aria-hidden>·</span>
      <time dateTime={`${item.published_at}Z`}>{timeAgo(item.published_at, now)}</time>
    </div>
  );
}

/** Dış bağlantı: haberin tamamı yayıncının sitesinde okunur. */
function External({ href, children, className = "" }: { href: string; children: React.ReactNode; className?: string }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className={`headline-link block ${className}`}>
      {children}
    </a>
  );
}

/**
 * Haberde geçen piyasaların o anki durumu. Örn. Bitcoin haberinin altında:
 * "Bitcoin 87.412 $ ▼ −%4,3 · Sıra dışı". Sitenin farkı tam olarak bu bağlam.
 */
export function ContextChips({ tags, market, max = 3 }: { tags: string[]; market: Market; max?: number }) {
  const items = tags.map((t) => market.get(t)).filter((x): x is OverviewItem => !!x).slice(0, max);
  if (!items.length) return null;
  return (
    <div className="mt-2 flex flex-wrap gap-1.5">
      {items.map((it) => {
        const daily = it.moves.find((m) => m.horizon === "1G") ?? it.moves[0];
        const rarity = it.level && it.level !== "normal"
          ? it.moves.map(raritySentence).find(Boolean) ?? undefined
          : undefined;
        return (
          <Link
            key={it.code}
            href={`/gosterge/${it.code}`}
            title={rarity ? `${it.name}: ${rarity}` : `${it.name} · ${formatDate(it.last_date)}`}
            className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface px-2.5 py-0.5 text-xs hover:border-accent"
          >
            <span className="font-semibold">{SHORT_NAME[it.code] ?? it.name}</span>
            <span className="tabular text-muted">{formatValue(it.last_value, it.unit)}</span>
            {daily ? <ChangeText text={formatChange(daily.change, daily.unit)} value={daily.change} muted={!!it.last_error} /> : null}
            {it.level && it.level !== "normal" ? <LevelBadge level={it.level} compact /> : null}
          </Link>
        );
      })}
    </div>
  );
}

/** Manşet: büyük fotoğraf üstünde başlık. */
export function HeroNews({ item, now, market }: { item: NewsItem; now: number; market: Market }) {
  return (
    <article>
      <External href={item.link}>
        <div className="relative overflow-hidden rounded-lg">
          <NewsImage src={item.image} alt="" className="aspect-[16/9] w-full" label={item.source_name} priority />
          <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/85 via-black/50 to-transparent p-5 pt-24">
            <span className="kicker !text-white/90">{NEWS_CATEGORY_LABEL[item.category] ?? item.category}</span>
            <h2 className="headline mt-1 text-2xl font-bold leading-tight text-white md:text-4xl">{item.title}</h2>
          </div>
        </div>
      </External>
      {item.summary ? <p className="mt-3 text-[1.05rem] leading-relaxed">{item.summary}</p> : null}
      <div className="mt-2"><Meta item={item} now={now} /></div>
      <ContextChips tags={item.tags} market={market} />
    </article>
  );
}

/** Fotoğraflı kart (öne çıkanlar, gündem ızgarası). */
export function NewsCard({ item, now, market, showSummary = false }: { item: NewsItem; now: number; market: Market; showSummary?: boolean }) {
  return (
    <article className="flex flex-col">
      <External href={item.link}>
        {item.image ? (
          <NewsImage src={item.image} alt="" className="mb-3 aspect-[16/10] w-full rounded-md" label={item.source_name} />
        ) : null}
        <Kicker>{NEWS_CATEGORY_LABEL[item.category] ?? item.category}</Kicker>
        <h3 className={`headline mt-1 font-bold leading-snug ${item.image ? "text-lg" : "text-xl"}`}>{item.title}</h3>
      </External>
      {(showSummary || !item.image) && item.summary ? (
        <p className="mt-1.5 line-clamp-3 text-sm text-muted">{item.summary}</p>
      ) : null}
      <div className="mt-2"><Meta item={item} now={now} /></div>
      <ContextChips tags={item.tags} market={market} max={2} />
    </article>
  );
}

/** Yatay satır: solda küçük fotoğraf, sağda başlık + özet. */
export function NewsRow({ item, now, market }: { item: NewsItem; now: number; market: Market }) {
  return (
    <article className="flex gap-4 border-b border-line py-4 first:pt-0 last:border-0">
      <div className="min-w-0 flex-1">
        <Kicker>{NEWS_CATEGORY_LABEL[item.category] ?? item.category}</Kicker>
        <External href={item.link}>
          <h3 className="headline mt-0.5 text-lg font-bold leading-snug">{item.title}</h3>
        </External>
        {item.summary ? <p className="mt-1 line-clamp-2 text-sm text-muted">{item.summary}</p> : null}
        <div className="mt-1.5"><Meta item={item} now={now} /></div>
        <ContextChips tags={item.tags} market={market} />
      </div>
      {item.image ? (
        <External href={item.link} className="shrink-0">
          <NewsImage src={item.image} alt="" className="aspect-[4/3] w-28 rounded-md sm:w-44" />
        </External>
      ) : null}
    </article>
  );
}

/** Son dakika: saat + başlık listesi. */
export function LatestList({ items, now }: { items: NewsItem[]; now: number }) {
  return (
    <ol className="divide-y divide-line">
      {items.map((it) => (
        <li key={it.id} className="flex gap-3 py-2.5">
          <time className="w-12 shrink-0 pt-0.5 text-xs font-semibold tabular text-accent" dateTime={`${it.published_at}Z`}>
            {newsClock(it.published_at, now)}
          </time>
          <External href={it.link} className="min-w-0">
            <span className="headline serif text-[0.95rem] font-semibold leading-snug">{it.title}</span>
            <span className="mt-0.5 block text-xs text-muted">{it.source_name}</span>
          </External>
        </li>
      ))}
    </ol>
  );
}

function storyValue(story: Story) {
  return (v: number) => formatValue(v, story.value_unit);
}

/** Radar analizi manşeti: kapak görseli olarak grafik. */
export function StoryHero({ story }: { story: Story }) {
  return (
    <article>
      <Link href={`/analiz/${story.slug}`} className="headline-link block">
        <div className="overflow-hidden rounded-lg border border-line bg-surface p-4">
          <div className="mb-2 flex items-center justify-between gap-3">
            <span className="kicker">Radar analiz · {story.kicker}</span>
            <LevelBadge level={story.level} />
          </div>
          <AreaChart points={story.spark} markDate={story.date} valueLabel={storyValue(story)} id={`hero-${story.slug}`} />
        </div>
        <h2 className="headline mt-3 text-2xl font-bold leading-tight md:text-4xl">{story.headline}</h2>
      </Link>
      <p className="mt-2 text-[1.05rem] leading-relaxed text-muted">{story.dek}</p>
    </article>
  );
}

/** Radar analizi kartı: büyük değişim rakamı + minik grafik. */
export function StoryCard({ story }: { story: Story }) {
  return (
    <article className="card flex h-full flex-col p-4">
      <div className="flex items-center justify-between gap-2">
        <span className="kicker">{story.kicker}</span>
        <LevelBadge level={story.level} />
      </div>
      <Link href={`/analiz/${story.slug}`} className="headline-link mt-1 block">
        <h3 className="headline text-lg font-bold leading-snug">{story.headline}</h3>
      </Link>
      <div className="mt-auto flex items-end justify-between gap-3 pt-3">
        <div>
          <div className="text-2xl font-bold">
            <ChangeText text={formatChange(story.change, story.unit)} value={story.change} />
          </div>
          <div className="text-xs text-muted">{formatDate(story.date)}</div>
        </div>
        <Sparkline points={story.spark} label={`${story.name} son 90 gözlem`} />
      </div>
    </article>
  );
}
