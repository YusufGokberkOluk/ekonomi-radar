/**
 * Sunucuda çizilen küçük SVG grafikler (tarayıcıya JavaScript gitmez).
 * - Sparkline: kartlardaki minik eğilim çizgisi
 * - AreaChart: analiz haberlerinin "kapak görseli" olarak kullanılan alan grafiği
 * Renk: dönem başına göre yükselişte --up, düşüşte --down. Değer metinleri mürekkep renginde.
 */

type Pt = [string, number];

function scale(points: Pt[], w: number, h: number, pad: { t: number; r: number; b: number; l: number }) {
  const vals = points.map((p) => p[1]);
  const min = Math.min(...vals);
  const max = Math.max(...vals);
  const span = max - min || Math.abs(max) || 1;
  const x = (i: number) => pad.l + (i / Math.max(points.length - 1, 1)) * (w - pad.l - pad.r);
  const y = (v: number) => pad.t + (1 - (v - min) / span) * (h - pad.t - pad.b);
  return { x, y, min, max };
}

function pathFor(points: Pt[], x: (i: number) => number, y: (v: number) => number) {
  return points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p[1]).toFixed(1)}`).join("");
}

export function Sparkline({ points, width = 120, height = 36, label }: { points: Pt[]; width?: number; height?: number; label?: string }) {
  if (points.length < 2) return null;
  const { x, y } = scale(points, width, height, { t: 3, r: 3, b: 3, l: 1 });
  const up = points[points.length - 1][1] >= points[0][1];
  const color = up ? "var(--up)" : "var(--down)";
  const line = pathFor(points, x, y);
  const last = points.length - 1;
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label ?? "Eğilim grafiği"}>
      <path d={`${line}L${x(last)},${height}L${x(0)},${height}Z`} fill={color} opacity={0.1} />
      <path d={line} fill="none" stroke={color} strokeWidth={1.75} strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={x(last)} cy={y(points[last][1])} r={2.5} fill={color} />
    </svg>
  );
}

/** Analiz haberinin kapak grafiği: alan + son değer + hareketin olduğu günün işareti. */
export function AreaChart({
  points, markDate, valueLabel, height = 300, id,
}: { points: Pt[]; markDate?: string; valueLabel?: (v: number) => string; height?: number; id: string }) {
  if (points.length < 2) return null;
  const width = 800;
  const pad = { t: 24, r: 70, b: 26, l: 12 };
  const { x, y, min, max } = scale(points, width, height, pad);
  const up = points[points.length - 1][1] >= points[0][1];
  const color = up ? "var(--up)" : "var(--down)";
  const line = pathFor(points, x, y);
  const last = points.length - 1;
  const markIndex = markDate ? points.findIndex((p) => p[0] >= markDate) : -1;
  const fmt = valueLabel ?? ((v: number) => v.toLocaleString("tr-TR", { maximumFractionDigits: 2 }));
  const months = new Intl.DateTimeFormat("tr-TR", { month: "short", timeZone: "UTC" });
  const ticks = [0, Math.floor(last / 2), last];
  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="h-auto w-full" role="img" aria-label="Fiyat grafiği">
      <defs>
        <linearGradient id={`g-${id}`} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" stopColor={color} stopOpacity={0.28} />
          <stop offset="100%" stopColor={color} stopOpacity={0} />
        </linearGradient>
      </defs>
      {[max, (max + min) / 2, min].map((v, i) => (
        <g key={i}>
          <line x1={pad.l} x2={width - pad.r} y1={y(v)} y2={y(v)} stroke="var(--grid)" strokeWidth={1} />
          <text x={width - pad.r + 8} y={y(v) + 4} fontSize={12} fill="var(--muted)" className="tabular">{fmt(v)}</text>
        </g>
      ))}
      <path d={`${line}L${x(last)},${height - pad.b}L${x(0)},${height - pad.b}Z`} fill={`url(#g-${id})`} />
      <path d={line} fill="none" stroke={color} strokeWidth={2} strokeLinejoin="round" />
      {markIndex >= 0 ? (
        <g>
          <line x1={x(markIndex)} x2={x(markIndex)} y1={pad.t - 8} y2={height - pad.b} stroke="var(--ink)" strokeDasharray="3 3" strokeWidth={1} />
          <circle cx={x(markIndex)} cy={y(points[markIndex][1])} r={5} fill={color} stroke="var(--surface)" strokeWidth={2} />
        </g>
      ) : null}
      <circle cx={x(last)} cy={y(points[last][1])} r={4} fill={color} stroke="var(--surface)" strokeWidth={2} />
      {ticks.map((i) => (
        <text key={i} x={x(i)} y={height - 6} fontSize={12} fill="var(--muted)" textAnchor={i === 0 ? "start" : i === last ? "end" : "middle"}>
          {months.format(new Date(`${points[i][0]}T00:00:00Z`))}
        </text>
      ))}
    </svg>
  );
}
