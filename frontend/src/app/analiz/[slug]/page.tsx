import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import LineChart from "@/components/LineChart";
import { ContextChips, LatestList, type Market } from "@/components/news";
import { ChangeText, ErrorCard, LevelBadge, SectionTitle, Skeleton, ToneBadge } from "@/components/ui";
import { tryApi, type NewsList, type OverviewItem, type Series, type Story } from "@/lib/api";
import { formatChange, formatDate } from "@/lib/format";
import { requestNow } from "@/lib/time";

export default function StoryPage({ params }: PageProps<"/analiz/[slug]">) {
  return (
    <Suspense fallback={<Skeleton h={700} />}>
      <Article params={params} />
    </Suspense>
  );
}

async function Article({ params }: { params: PageProps<"/analiz/[slug]">["params"] }) {
  const { slug } = await params;
  const { data: story, error } = await tryApi<Story>(`/api/stories/${encodeURIComponent(slug)}`);
  if (error?.status === 404) notFound();
  if (error) return <ErrorCard message={error.message} />;

  const start = new Date(`${story.date}T00:00:00Z`);
  start.setUTCFullYear(start.getUTCFullYear() - 1);
  const [series, news, overview] = await Promise.all([
    tryApi<Series>(`/api/indicators/${story.code}/series?start=${start.toISOString().slice(0, 10)}`),
    tryApi<NewsList>(`/api/news?code=${story.code}&limit=8`),
    tryApi<OverviewItem[]>("/api/overview"),
  ]);
  const now = await requestNow();
  const market: Market = new Map((overview.data ?? []).map((i) => [i.code, i]));
  const points: [string, number][] = (series.data?.points ?? []).map((p) => [p.date, p.value]);

  return (
    <article className="grid gap-10 lg:grid-cols-12">
      <div className="lg:col-span-8">
        <div className="flex items-center gap-3">
          <span className="kicker">Radar analiz · {story.kicker}</span>
          <LevelBadge level={story.level} />
        </div>
        <h1 className="mt-2 text-3xl font-bold leading-tight tracking-tight md:text-5xl">{story.headline}</h1>
        <p className="serif mt-3 text-xl leading-relaxed text-muted">{story.dek}</p>
        <div className="mt-4 flex flex-wrap items-center gap-x-3 border-y border-line py-2 text-xs text-muted">
          <span className="font-semibold text-ink">Ekonomi Radar veri masası</span>
          <span aria-hidden>·</span>
          <time dateTime={story.date}>{formatDate(story.date, true)} verisi</time>
          <span aria-hidden>·</span>
          <span>Verilerden otomatik yazıldı</span>
        </div>

        <figure className="card mt-6 p-4">
          {points.length ? (
            <LineChart
              lines={[{ name: story.name, points }]}
              format="deger"
              unit={story.value_unit}
              marker={{ date: story.date, text: "Hareket" }}
              height={340}
              label={`${story.name}, son bir yıl`}
            />
          ) : <p className="text-sm text-muted">Grafik verisi alınamadı.</p>}
          <figcaption className="mt-2 text-xs text-muted">{story.name}, son bir yıl. Ok, haberdeki hareketin tarihini gösterir.</figcaption>
        </figure>

        <div className="article-body mt-8">
          {story.body.map((p, i) => <p key={i}>{p}</p>)}
        </div>

        {story.similar ? (
          <section className="mt-10">
            <SectionTitle sub={`Bu büyüklükteki son ${story.similar.items.length} benzer hareket ve sonraki ${story.similar.forward_days} gün.`}>
              Tarihte benzerleri
            </SectionTitle>
            <div className="card overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-line text-left text-xs text-muted">
                    <th className="px-3 py-2 font-medium">Tarih</th>
                    <th className="px-3 py-2 text-right font-medium">Hareket</th>
                    <th className="px-3 py-2 text-right font-medium">Sonraki {story.similar.forward_days} gün</th>
                    <th className="px-3 py-2"><span className="sr-only">O gün</span></th>
                  </tr>
                </thead>
                <tbody>
                  {story.similar.items.map((r) => (
                    <tr key={r.date} className="border-b border-line last:border-0">
                      <td className="px-3 py-2 tabular">{formatDate(r.date)}</td>
                      <td className="px-3 py-2 text-right"><ChangeText text={formatChange(r.change, story.similar!.unit)} value={r.change} /></td>
                      <td className="px-3 py-2 text-right"><ChangeText text={formatChange(r.after_change, story.similar!.unit)} value={r.after_change} /></td>
                      <td className="px-3 py-2 text-right">
                        <Link href={`/tarih?d=${r.date}`} className="text-xs text-accent hover:underline">O gün ne oldu?</Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        ) : null}
        <p className="mt-8 text-xs text-muted">
          Bu metin yalnızca piyasa verilerinden üretilmiştir; hareketin nedenine dair yorum içermez. Yatırım tavsiyesi değildir.
        </p>
      </div>

      <aside className="space-y-8 lg:col-span-4">
        <section className="card p-4">
          <h2 className="text-lg font-bold">Rakamlarla</h2>
          <dl className="mt-2">
            {story.facts.map((f) => (
              <div key={f.label} className="flex justify-between gap-3 border-b border-line py-2 text-sm last:border-0">
                <dt className="text-muted">{f.label}</dt>
                <dd className="text-right font-semibold tabular">{f.value}</dd>
              </div>
            ))}
          </dl>
          <Link href={`/gosterge/${story.code}`} className="mt-3 inline-block text-sm font-semibold text-accent hover:underline">
            {story.name} sayfası →
          </Link>
        </section>

        {story.related.length ? (
          <section>
            <SectionTitle>İlgili piyasalar</SectionTitle>
            <ContextChips tags={story.related} market={market} max={6} />
          </section>
        ) : null}

        {story.pillar ? (
          <section>
            <SectionTitle>Büyük resim</SectionTitle>
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="text-xs text-muted">{story.pillar.title}</div>
                <div className="serif font-semibold">{story.pillar.status}</div>
              </div>
              <ToneBadge tone={story.pillar.tone} />
            </div>
            <dl className="mt-3 space-y-1 text-xs">
              {story.pillar.facts.map((f) => (
                <div key={f.label} className="flex justify-between gap-2">
                  <dt className="text-muted">{f.label}</dt><dd className="font-medium tabular">{f.value}</dd>
                </div>
              ))}
            </dl>
          </section>
        ) : null}

        <section>
          <SectionTitle>{story.name} haberleri</SectionTitle>
          {news.data?.items.length ? <LatestList items={news.data.items} now={now} /> : (
            <p className="text-sm text-muted">Son iki haftada bu piyasayla ilgili haber bulunamadı.</p>
          )}
        </section>
      </aside>
    </article>
  );
}
