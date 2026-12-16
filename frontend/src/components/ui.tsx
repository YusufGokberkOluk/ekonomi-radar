/** Küçük, sunucuda çalışan ortak parçalar: rozetler, hata kartı, iskelet. */

import type { Level, Tone } from "@/lib/api";
import { LEVEL_LABEL } from "@/lib/format";

/* Durum simgeleri: renk tek başına anlam taşımasın diye her durumun kendi şekli var. */
function Icon({ shape, color }: { shape: "dot" | "triangle" | "diamond" | "octagon" | "circle-ring"; color: string }) {
  const common = { width: 12, height: 12, viewBox: "0 0 12 12", "aria-hidden": true } as const;
  switch (shape) {
    case "triangle":
      return <svg {...common}><path d="M6 1 11 10.5H1Z" fill={color} /></svg>;
    case "diamond":
      return <svg {...common}><path d="M6 0.5 11.5 6 6 11.5 0.5 6Z" fill={color} /></svg>;
    case "octagon":
      return <svg {...common}><path d="M3.8 0.5h4.4l3.3 3.3v4.4l-3.3 3.3H3.8L0.5 8.2V3.8Z" fill={color} /></svg>;
    case "circle-ring":
      return <svg {...common}><circle cx="6" cy="6" r="4.5" fill="none" stroke={color} strokeWidth="1.5" /></svg>;
    default:
      return <svg {...common}><circle cx="6" cy="6" r="5" fill={color} /></svg>;
  }
}

const LEVEL_STYLE: Record<Level, { color: string; shape: "dot" | "triangle" | "diamond" | "octagon" | "circle-ring" }> = {
  normal: { color: "var(--muted)", shape: "circle-ring" },
  dikkat: { color: "var(--status-warning)", shape: "triangle" },
  sira_disi: { color: "var(--status-serious)", shape: "diamond" },
  asiri: { color: "var(--status-critical)", shape: "octagon" },
};

export function LevelBadge({ level, compact = false }: { level: Level | null; compact?: boolean }) {
  if (!level) return null;
  const s = LEVEL_STYLE[level];
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-xs font-medium text-ink" title="Sıra dışılık seviyesi">
      <Icon shape={s.shape} color={s.color} />
      {!compact || level !== "normal" ? LEVEL_LABEL[level] : null}
    </span>
  );
}

const TONE_STYLE: Record<Tone, { color: string; shape: "dot" | "triangle" | "circle-ring"; label: string }> = {
  olumlu: { color: "var(--status-good)", shape: "dot", label: "Destekleyici" },
  notr: { color: "var(--muted)", shape: "circle-ring", label: "Nötr" },
  olumsuz: { color: "var(--status-serious)", shape: "triangle", label: "Baskı" },
};

export function ToneBadge({ tone }: { tone: Tone }) {
  const s = TONE_STYLE[tone];
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-xs font-medium text-ink">
      <Icon shape={s.shape} color={s.color} />
      {s.label}
    </span>
  );
}

export function ErrorCard({ title = "Veri alınamadı", message }: { title?: string; message: string }) {
  return (
    <div className="card border-l-4 p-4" style={{ borderLeftColor: "var(--status-critical)" }} role="alert">
      <div className="flex items-center gap-2 font-medium">
        <Icon shape="octagon" color="var(--status-critical)" />
        {title}
      </div>
      <p className="mt-1 text-sm text-muted">{message}</p>
    </div>
  );
}

export function Skeleton({ h = 120, className = "" }: { h?: number; className?: string }) {
  return <div className={`card animate-pulse bg-surface-2 ${className}`} style={{ height: h }} aria-hidden />;
}

export function SectionTitle({ children, sub, action }: { children: React.ReactNode; sub?: React.ReactNode; action?: React.ReactNode }) {
  return (
    <div className="mb-4 border-t-2 border-ink pt-2">
      <div className="flex items-baseline justify-between gap-4">
        <h2 className="text-xl font-bold tracking-tight">{children}</h2>
        {action ? <div className="text-sm">{action}</div> : null}
      </div>
      {sub ? <p className="mt-0.5 text-sm text-muted">{sub}</p> : null}
    </div>
  );
}

/** Değişim: yükselişte yeşil ▲, düşüşte kırmızı ▼ (renk tek başına anlam taşımaz, ok ve işaret de var). */
export function ChangeText({ text, value, muted = false }: { text: string; value: number | null | undefined; muted?: boolean }) {
  const dir = value === null || value === undefined || value === 0 ? 0 : value > 0 ? 1 : -1;
  const color = muted || dir === 0 ? "var(--muted)" : dir > 0 ? "var(--up)" : "var(--down)";
  return (
    <span className="tabular whitespace-nowrap font-medium" style={{ color }}>
      {dir ? <span aria-hidden className="mr-0.5 text-[0.7em]">{dir > 0 ? "▲" : "▼"}</span> : null}
      {text}
    </span>
  );
}
