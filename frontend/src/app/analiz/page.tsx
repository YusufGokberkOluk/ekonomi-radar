import type { Metadata } from "next";
import { Suspense } from "react";
import { StoryCard, StoryHero } from "@/components/news";
import { ErrorCard, Skeleton } from "@/components/ui";
import { tryApi, type Story } from "@/lib/api";

export const metadata: Metadata = { title: "Radar Analiz" };

export default function AnalysisIndex() {
  return (
    <div>
      <h1 className="text-3xl font-bold tracking-tight">Radar analiz</h1>
      <p className="mt-1 max-w-3xl text-muted">
        Bir piyasa kendi normal oynaklığının en az iki katı hareket ettiğinde burada bir analiz haberi çıkar: ne kadar büyük,
        tarihte kaç kez olmuş, benzerlerinden sonra ne olmuş, aynı anda başka neler oynamış. Metinler verilerden otomatik
        yazılır; nedenler hakkında tahmin yürütmez.
      </p>
      <Suspense fallback={<Skeleton h={500} className="mt-6" />}>
        <List />
      </Suspense>
    </div>
  );
}

async function List() {
  const { data, error } = await tryApi<Story[]>("/api/stories");
  if (error) return <div className="mt-6"><ErrorCard message={error.message} /></div>;
  if (!data.length) {
    return (
      <div className="card mt-6 p-6">
        <p className="serif text-xl font-semibold">Piyasalar sakin.</p>
        <p className="mt-1 text-muted">Son günlerde hiçbir göstergede olağan dışı bir hareket yok.</p>
      </div>
    );
  }
  const [first, ...rest] = data;
  return (
    <div className="mt-6 space-y-8">
      <div className="max-w-4xl"><StoryHero story={first} /></div>
      {rest.length ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {rest.map((s) => <StoryCard key={s.slug} story={s} />)}
        </div>
      ) : null}
    </div>
  );
}
