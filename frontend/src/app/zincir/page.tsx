import type { Metadata } from "next";
import { Suspense } from "react";
import { ErrorCard, Skeleton } from "@/components/ui";
import { tryApi, type Genesis } from "@/lib/api";
import { formatNumber } from "@/lib/format";

export const metadata: Metadata = { title: "Satoshi'nin cüzdanı" };

const dt = new Intl.DateTimeFormat("tr-TR", {
  day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Europe/Istanbul",
});

export default function ChainPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Satoshi&apos;nin cüzdanı</h1>
        <div className="mt-2 max-w-3xl space-y-2 text-muted">
          <p>
            Bitcoin&apos;in ilk bloğu (genesis, 3 Ocak 2009) 50 BTC ödülü bu adrese yazdı. Bu ödül teknik olarak hiç
            harcanamaz. Yıllar içinde insanlar adrese sembolik küçük miktarlar gönderdi; bakiye bu yüzden artıyor.
          </p>
          <p>
            Adresten bir <strong className="text-ink">çıkış</strong> olması, adresin anahtarına birinin sahip olduğunu
            gösterir. Bu, Satoshi&apos;nin (ya da anahtarı ele geçiren birinin) hareket ettiği anlamına gelir ve piyasada
            büyük bir şok yaratır. &quot;Satoshi&apos;nin cüzdanı hareket etti&quot; haberi gördüğünüzde ilk bakılacak yer
            burası.
          </p>
          <p className="text-sm">
            Not: Satoshi&apos;ye atfedilen ~1,1 milyon BTC, 2009-2010&apos;da kazılmış binlerce ayrı adreste duruyor. Burada
            sadece en sembolik olanı izleniyor.
          </p>
        </div>
      </div>
      <Suspense fallback={<Skeleton h={400} />}>
        <Status />
      </Suspense>
    </div>
  );
}

async function Status() {
  const { data, error } = await tryApi<Genesis>("/api/onchain/genesis");
  if (error) return <ErrorCard title="Blokzincir verisi alınamadı" message={error.message} />;
  return (
    <div className="space-y-4">
      <div
        className="card border-l-4 p-5"
        style={{ borderLeftColor: data.satoshi_moved ? "var(--status-critical)" : "var(--status-good)" }}
      >
        <p className="text-lg font-semibold">
          {data.satoshi_moved ? "Adresten çıkış tespit edildi" : "Adresten hiç çıkış yok"}
        </p>
        <p className="mt-1 text-sm text-muted">
          {data.satoshi_moved
            ? `${data.outgoing_count} çıkış işlemi görünüyor. Bu tarihi bir gelişme olabilir; haberleri ve blokzincir gezginini kontrol edin.`
            : "2009'dan bu yana bu adresten tek bir satoshi bile harcanmadı."}
          {data.pending_tx_count ? ` Onay bekleyen ${data.pending_tx_count} işlem var.` : ""}
        </p>
        <dl className="mt-4 grid grid-cols-2 gap-4 text-sm md:grid-cols-4">
          <Fact label="Bakiye" value={`${formatNumber(data.balance_btc, 2)} BTC`} />
          <Fact label="Toplam gelen" value={`${formatNumber(data.received_btc, 2)} BTC`} />
          <Fact label="İşlem sayısı" value={formatNumber(data.tx_count, 0)} />
          <Fact label="Çıkış işlemi" value={formatNumber(data.outgoing_count, 0)} />
        </dl>
      </div>

      {data.recent.length ? (
        <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <caption className="px-3 pt-3 text-left font-medium">Son işlemler</caption>
            <thead>
              <tr className="border-b border-line text-left text-xs text-muted">
                <th className="px-3 py-2 font-medium">Zaman</th>
                <th className="px-3 py-2 font-medium">Yön</th>
                <th className="px-3 py-2 text-right font-medium">Miktar</th>
                <th className="px-3 py-2 font-medium">İşlem</th>
              </tr>
            </thead>
            <tbody>
              {data.recent.map((t, i) => (
                <tr key={t.txid ?? i} className="border-b border-line last:border-0">
                  <td className="px-3 py-2 tabular">
                    {t.block_time ? dt.format(new Date(t.block_time * 1000)) : "Onay bekliyor"}
                  </td>
                  <td className="px-3 py-2">{t.direction === "giris" ? "Giriş" : "Çıkış"}</td>
                  <td className="px-3 py-2 text-right tabular">{formatNumber(t.btc, 8)} BTC</td>
                  <td className="px-3 py-2 font-mono text-xs">
                    {t.txid ? (
                      <a href={`https://mempool.space/tx/${t.txid}`} className="text-accent hover:underline" target="_blank" rel="noreferrer">
                        {t.txid.slice(0, 10)}…
                      </a>
                    ) : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      <p className="text-xs text-muted">
        Adres: <span className="font-mono">{data.address}</span> ·{" "}
        <a href={data.explorer_url} className="text-accent hover:underline" target="_blank" rel="noreferrer">
          mempool.space&apos;te aç
        </a>{" "}
        · Son güncelleme: {dt.format(new Date(data.updated_at))}
      </p>
    </div>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="font-medium tabular">{value}</dd>
    </div>
  );
}
