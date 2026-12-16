/** Gösterge kartları ve tabloları ("Bugün ne oldu?", tarihsel anlık görüntü). */

import Link from "next/link";
import type { Move, OverviewItem, SnapshotItem } from "@/lib/api";
import {
  CATEGORY_LABEL, HORIZON_LABEL, formatChange, formatDate, formatValue, formatZ,
  lastSeenSentence, raritySentence, recentCountSentence,
} from "@/lib/format";
import { ChangeText, LevelBadge } from "./ui";

const HORIZONS = ["1G", "1H", "1A"] as const;

function moveFor(item: OverviewItem, h: string): Move | undefined {
  return item.moves.find((m) => m.horizon === h);
}

/** Bir göstergenin en dikkat çekici hareketi (skoru belirleyen ya da son 7 günün zirvesi). */
function headlineMove(item: OverviewItem): Move | null {
  const scoring = item.score_horizon ? moveFor(item, item.score_horizon) ?? null : null;
  const peak = item.recent_peak;
  if (peak && (!scoring || (peak.z !== null && scoring.z !== null && Math.abs(peak.z) > Math.abs(scoring.z)))) {
    return peak;
  }
  return scoring;
}

function MoveFacts({ move, isPeak }: { move: Move; isPeak: boolean }) {
  const lines = [raritySentence(move), recentCountSentence(move), lastSeenSentence(move)].filter(Boolean) as string[];
  if (!lines.length && !isPeak) return null;
  return (
    <div className="mt-3 border-t border-line pt-3 text-sm">
      {isPeak ? (
        <p className="text-muted">
          {formatDate(move.date)} günü: <ChangeText text={formatChange(move.change, move.unit)} value={move.change} />{" "}
          ({formatZ(move.z)})
        </p>
      ) : null}
      {lines.length ? (
        <ul className="mt-1 space-y-0.5">
          {lines.map((l, i) => (
            <li key={i} className={i === 0 ? "font-medium first-letter:uppercase" : "text-muted"}>
              {l}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

export function MoverCard({ item }: { item: OverviewItem }) {
  const head = headlineMove(item);
  const isPeak = !!head && head === item.recent_peak && head.horizon === "1G" && head.date !== item.last_date;
  const level = head?.level ?? item.level;
  return (
    <article className="card flex flex-col p-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <Link href={`/gosterge/${item.code}`} className="font-semibold hover:underline">
            {item.name}
          </Link>
          <div className="text-xs text-muted">
            {CATEGORY_LABEL[item.category] ?? item.category} · {formatDate(item.last_date)}
          </div>
        </div>
        <LevelBadge level={level} />
      </div>
      <div className="mt-2 text-2xl font-semibold tabular">{formatValue(item.last_value, item.unit)}</div>
      <dl className="mt-2 grid grid-cols-3 gap-2 text-sm">
        {HORIZONS.map((h) => {
          const m = moveFor(item, h);
          return (
            <div key={h}>
              <dt className="text-xs text-muted">{HORIZON_LABEL[h]}</dt>
              <dd className="font-medium">
                {m ? <ChangeText text={formatChange(m.change, m.unit)} value={m.change} /> : "—"}
              </dd>
              <dd className="text-xs text-muted tabular">{m ? formatZ(m.z) : ""}</dd>
            </div>
          );
        })}
      </dl>
      {head && head.level !== "normal" ? <MoveFacts move={head} isPeak={isPeak} /> : null}
    </article>
  );
}

/** Kompakt tablo: tüm göstergeler, her ufukta değişim ve sıra dışılık. */
export function IndicatorTable({ items, showAfter = false }: { items: (OverviewItem | SnapshotItem)[]; showAfter?: boolean }) {
  return (
    <div className="card overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-line text-left text-xs text-muted">
            <th className="px-3 py-2 font-medium">Gösterge</th>
            <th className="px-3 py-2 text-right font-medium">Değer</th>
            {HORIZONS.map((h) => (
              <th key={h} className="px-3 py-2 text-right font-medium">{HORIZON_LABEL[h]}</th>
            ))}
            <th className="px-3 py-2 font-medium">Seviye</th>
            {showAfter ? <th className="px-3 py-2 text-right font-medium">Sonraki 30 gün</th> : null}
          </tr>
        </thead>
        <tbody>
          {items.map((it) => {
            const after = showAfter ? (it as SnapshotItem) : null;
            return (
              <tr key={it.code} className="border-b border-line last:border-0">
                <td className="px-3 py-2">
                  <Link href={`/gosterge/${it.code}`} className="font-medium hover:underline">{it.name}</Link>
                  <div className="text-xs text-muted">{formatDate(it.last_date)}</div>
                </td>
                <td className="px-3 py-2 text-right tabular">{formatValue(it.last_value, it.unit)}</td>
                {HORIZONS.map((h) => {
                  const m = moveFor(it, h);
                  return (
                    <td key={h} className="px-3 py-2 text-right">
                      {m ? (
                        <>
                          <ChangeText text={formatChange(m.change, m.unit)} value={m.change} />
                          <div className="text-xs text-muted tabular">{formatZ(m.z)}</div>
                        </>
                      ) : (
                        <span className="text-muted">—</span>
                      )}
                    </td>
                  );
                })}
                <td className="px-3 py-2"><LevelBadge level={it.level} compact /></td>
                {after ? (
                  <td className="px-3 py-2 text-right">
                    <ChangeText text={formatChange(after.after_change, after.change_unit)} value={after.after_change} />
                  </td>
                ) : null}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
