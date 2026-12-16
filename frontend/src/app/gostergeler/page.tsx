import type { Metadata } from "next";
import { Suspense } from "react";
import { IndicatorTable } from "@/components/indicators";
import { ErrorCard, SectionTitle, Skeleton } from "@/components/ui";
import { tryApi, type Meta, type OverviewItem } from "@/lib/api";
import { CATEGORY_LABEL, formatDateTime, formatNumber } from "@/lib/format";

export const metadata: Metadata = { title: "Göstergeler" };

const ORDER = ["borsa", "emtia", "kur", "faiz", "risk", "likidite", "kripto"];

const WHY: Record<string, string> = {
  borsa: "Şirketlerin değeri; risk iştahının en doğrudan ölçüsü.",
  emtia: "Altın güvenli liman, bakır büyüme, petrol ve gaz enflasyon tarafı.",
  kur: "Dolar küresel finansmanın para birimi; güçlenmesi çoğu varlığı baskılar.",
  faiz: "Paranın fiyatı. Diğer her şeyin değerlemesi buna bağlı.",
  risk: "Korku ve kredi stresi. Sert düşüşlerde ilk bunlar fırlar.",
  likidite: "Sistemdeki para miktarı. Uzun vadeli yönün ana belirleyicisi.",
  kripto: "7/24 açık, kaldıraçlı ve likiditeye en duyarlı varlık sınıfı.",
};

export default function IndicatorsPage() {
  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Göstergeler</h1>
        <p className="mt-1 max-w-3xl text-muted">
          Takip edilen tüm seriler, kategorilere göre. Bir göstergenin adına tıklayınca uzun dönem grafiği ve
          tarihteki en büyük hareketleri açılır.
        </p>
        <Suspense fallback={null}>
          <MetaLine />
        </Suspense>
      </div>
      <Suspense fallback={<Skeleton h={600} />}>
        <Groups />
      </Suspense>
    </div>
  );
}

async function MetaLine() {
  const { data } = await tryApi<Meta>("/api/meta");
  if (!data) return null;
  return (
    <p className="mt-2 text-xs text-muted tabular">
      {data.indicator_count} gösterge · {formatNumber(data.observation_count, 0)} gözlem · son güncelleme{" "}
      {formatDateTime(data.last_fetched_at)}
    </p>
  );
}

async function Groups() {
  const { data, error } = await tryApi<OverviewItem[]>("/api/overview");
  if (error) return <ErrorCard message={error.message} />;
  const cats = [...new Set([...ORDER, ...data.map((d) => d.category)])];
  return (
    <>
      {cats.map((cat) => {
        const items = data.filter((d) => d.category === cat);
        if (!items.length) return null;
        return (
          <section key={cat}>
            <SectionTitle sub={WHY[cat]}>{CATEGORY_LABEL[cat] ?? cat}</SectionTitle>
            <IndicatorTable items={items} />
          </section>
        );
      })}
    </>
  );
}
