"use client";

/**
 * Çizgi grafik (TradingView lightweight-charts).
 *
 * Tasarım kuralları:
 * - Tek eksen. Farklı ölçekteki seriler ya aynı tabana endekslenir (olay = 100)
 *   ya da ayrı grafikte çizilir; asla iki ayrı y ekseni yok.
 * - Seri renkleri sabit sırayla (--series-1..6) atanır; metinler her zaman
 *   mürekkep renginde, renk sadece yanındaki küçük işarette.
 * - 2 ve daha fazla seride lejant var; fareyle gezinince değerleri gösteren
 *   bir ipucu kutusu çıkar.
 * - Renkler CSS değişkenlerinden okunur, açık/koyu tema değişince yeniden boyanır.
 */

import {
  ColorType,
  CrosshairMode,
  LineSeries,
  LineStyle,
  PriceScaleMode,
  createChart,
  createSeriesMarkers,
  type IChartApi,
  type ISeriesApi,
  type Time,
} from "lightweight-charts";
import { useEffect, useMemo, useRef, useState } from "react";

export type ChartLine = {
  name: string;
  /** [tarih "YYYY-AA-GG", değer] çiftleri, tarihe göre sıralı */
  points: [string, number][];
};

type Props = {
  lines: ChartLine[];
  /** Değer biçimlendirici (eksen ve ipucu). */
  format: "deger" | "endeks" | "bp";
  /** "deger" biçiminde birim ön eki / soneki */
  unit?: string;
  height?: number;
  /** İşaretlenecek tarih (ör. olay günü) */
  marker?: { date: string; text: string };
  /** Seçilebilir zaman aralıkları gösterilsin mi */
  ranges?: boolean;
  defaultRange?: RangeKey;
  /** Logaritmik ölçek seçeneği */
  allowLog?: boolean;
  /** Erişilebilirlik için grafiğin kısa açıklaması */
  label: string;
};

type RangeKey = "1A" | "6A" | "1Y" | "5Y" | "10Y" | "T";
const RANGES: { key: RangeKey; label: string; days: number | null }[] = [
  { key: "1A", label: "1A", days: 31 },
  { key: "6A", label: "6A", days: 183 },
  { key: "1Y", label: "1Y", days: 366 },
  { key: "5Y", label: "5Y", days: 1827 },
  { key: "10Y", label: "10Y", days: 3653 },
  { key: "T", label: "Tümü", days: null },
];

const MINUS = "−";
const nfCache = new Map<number, Intl.NumberFormat>();
function nf(d: number) {
  let f = nfCache.get(d);
  if (!f) {
    f = new Intl.NumberFormat("tr-TR", { minimumFractionDigits: d, maximumFractionDigits: d });
    nfCache.set(d, f);
  }
  return f;
}

function makeFormatter(format: Props["format"], unit?: string) {
  return (v: number) => {
    const a = Math.abs(v);
    const sign = v < 0 ? MINUS : "";
    if (format === "bp") return `${v > 0 ? "+" : sign}${nf(0).format(a)} bp`;
    if (format === "endeks") return sign + nf(1).format(a);
    const d = unit === "yuzde" ? 2 : a >= 1000 ? 0 : a >= 1 ? 2 : 4;
    const pre = unit === "usd" || unit === "milyar_usd" ? "$" : unit === "try" ? "₺" : unit === "jpy" ? "¥" : unit === "yuzde" ? "%" : "";
    const suf = unit === "milyar_usd" ? " mlr" : "";
    return `${sign}${pre}${nf(d).format(a)}${suf}`;
  };
}

function readTheme() {
  const s = getComputedStyle(document.documentElement);
  const v = (name: string) => s.getPropertyValue(name).trim();
  return {
    surface: v("--surface"),
    ink: v("--ink"),
    muted: v("--muted"),
    grid: v("--grid"),
    axis: v("--axis"),
    series: [1, 2, 3, 4, 5, 6].map((i) => v(`--series-${i}`)),
  };
}

function timeToIso(t: Time): string {
  if (typeof t === "string") return t;
  if (typeof t === "number") return new Date(t * 1000).toISOString().slice(0, 10);
  return `${t.year}-${String(t.month).padStart(2, "0")}-${String(t.day).padStart(2, "0")}`;
}

const dateFmt = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });

function shiftDays(iso: string, days: number) {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() - days);
  return d.toISOString().slice(0, 10);
}

export default function LineChart({
  lines, format, unit, height = 320, marker, ranges = false, defaultRange = "1Y", allowLog = false, label,
}: Props) {
  const box = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const [range, setRange] = useState<RangeKey>(defaultRange);
  const [log, setLog] = useState(false);
  const [hover, setHover] = useState<{ left: number; y: number; date: string; values: (number | null)[] } | null>(null);

  const formatter = useMemo(() => makeFormatter(format, unit), [format, unit]);
  const lastDate = useMemo(
    () => lines.reduce((m, l) => (l.points.length && l.points[l.points.length - 1][0] > m ? l.points[l.points.length - 1][0] : m), ""),
    [lines],
  );

  // Grafiği bir kez kur; tema değişince renkleri güncelle.
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    let theme = readTheme();
    const chart = createChart(el, {
      height,
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: theme.surface },
        textColor: theme.muted,
        fontFamily: "system-ui, -apple-system, 'Segoe UI', sans-serif",
        fontSize: 12,
        attributionLogo: false,
      },
      grid: {
        vertLines: { visible: false },
        horzLines: { color: theme.grid },
      },
      rightPriceScale: { borderColor: theme.axis },
      timeScale: { borderColor: theme.axis },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: { color: theme.axis, labelVisible: false, style: LineStyle.Solid },
        horzLine: { color: theme.axis, labelVisible: false, style: LineStyle.Dashed },
      },
      localization: { locale: "tr-TR", priceFormatter: formatter },
      // Fare tekerleği sayfayı kaydırsın, grafiği değil (yakınlaştırma için aralık düğmeleri var).
      handleScroll: { mouseWheel: false, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
      handleScale: { mouseWheel: false, pinch: true, axisPressedMouseMove: true, axisDoubleClickReset: true },
    });
    chartRef.current = chart;

    const series: ISeriesApi<"Line">[] = lines.map((l, i) => {
      const s = chart.addSeries(LineSeries, {
        color: theme.series[i % theme.series.length],
        lineWidth: 2,
        priceLineVisible: false,
        lastValueVisible: lines.length <= 4,
        title: lines.length > 1 && lines.length <= 4 ? l.name : "",
        crosshairMarkerRadius: 4,
        crosshairMarkerBorderColor: theme.surface,
        crosshairMarkerBorderWidth: 2,
      });
      s.setData(l.points.map(([time, value]) => ({ time, value })));
      return s;
    });

    if (marker && series[0]) {
      createSeriesMarkers(series[0], [
        { time: marker.date, position: "aboveBar", shape: "arrowDown", color: theme.ink, text: marker.text },
      ]);
    }
    if (format === "endeks") {
      series[0]?.createPriceLine({ price: 100, color: theme.axis, lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: false });
    } else if (format === "bp") {
      series[0]?.createPriceLine({ price: 0, color: theme.axis, lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: false });
    }

    chart.subscribeCrosshairMove((p) => {
      if (!p.time || !p.point || p.point.x < 0 || p.point.y < 0) {
        setHover(null);
        return;
      }
      const values = series.map((s) => {
        const d = p.seriesData.get(s) as { value?: number } | undefined;
        return d && typeof d.value === "number" ? d.value : null;
      });
      const left = p.point.x > el.clientWidth - 200 ? p.point.x - 190 : p.point.x + 14;
      setHover({ left, y: p.point.y, date: timeToIso(p.time), values });
    });

    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const retheme = () => {
      theme = readTheme();
      chart.applyOptions({
        layout: { background: { type: ColorType.Solid, color: theme.surface }, textColor: theme.muted },
        grid: { horzLines: { color: theme.grid } },
        rightPriceScale: { borderColor: theme.axis },
        timeScale: { borderColor: theme.axis },
        crosshair: { vertLine: { color: theme.axis }, horzLine: { color: theme.axis } },
      });
      series.forEach((s, i) =>
        s.applyOptions({ color: theme.series[i % theme.series.length], crosshairMarkerBorderColor: theme.surface }),
      );
    };
    media.addEventListener("change", retheme);

    return () => {
      media.removeEventListener("change", retheme);
      chart.remove();
      chartRef.current = null;
    };
  }, [lines, format, formatter, height, marker]);

  // Zaman aralığı
  useEffect(() => {
    const chart = chartRef.current;
    if (!chart) return;
    if (!ranges) {
      chart.timeScale().fitContent();
      return;
    }
    const days = RANGES.find((r) => r.key === range)?.days ?? null;
    if (days === null || !lastDate) chart.timeScale().fitContent();
    else chart.timeScale().setVisibleRange({ from: shiftDays(lastDate, days), to: lastDate });
  }, [range, ranges, lastDate, lines]);

  // Ölçek
  useEffect(() => {
    chartRef.current?.priceScale("right").applyOptions({
      mode: log ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal,
    });
  }, [log, lines]);

  return (
    <figure className="m-0" aria-label={label}>
      {(ranges || allowLog || lines.length > 1) && (
        <div className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
          {lines.length > 1 && (
            <ul className="flex flex-wrap gap-x-4 gap-y-1" aria-label="Lejant">
              {lines.map((l, i) => (
                <li key={l.name} className="flex items-center gap-1.5">
                  <span aria-hidden className="inline-block h-0.5 w-4 rounded" style={{ background: `var(--series-${(i % 6) + 1})` }} />
                  <span className="text-ink">{l.name}</span>
                </li>
              ))}
            </ul>
          )}
          <div className="ml-auto flex items-center gap-1">
            {ranges &&
              RANGES.map((r) => (
                <button
                  key={r.key}
                  type="button"
                  onClick={() => setRange(r.key)}
                  aria-pressed={range === r.key}
                  className={`rounded-md px-2 py-1 text-xs tabular ${
                    range === r.key ? "bg-ink text-surface" : "text-muted hover:bg-surface-2"
                  }`}
                >
                  {r.label}
                </button>
              ))}
            {allowLog && (
              <button
                type="button"
                onClick={() => setLog((v) => !v)}
                aria-pressed={log}
                title="Logaritmik ölçek: uzun dönemde yüzde değişimleri eşit gösterir"
                className={`ml-2 rounded-md px-2 py-1 text-xs ${log ? "bg-ink text-surface" : "text-muted hover:bg-surface-2"}`}
              >
                Log
              </button>
            )}
          </div>
        </div>
      )}
      <div className="relative">
        <div ref={box} style={{ height }} />
        {hover && (
          <div
            role="status"
            className="pointer-events-none absolute z-10 min-w-40 rounded-lg border border-line bg-surface px-3 py-2 text-xs shadow-md"
            style={{ left: hover.left, top: Math.max(4, hover.y - 40) }}
          >
            <div className="mb-1 font-medium text-ink">{dateFmt.format(new Date(`${hover.date}T00:00:00Z`))}</div>
            {lines.map((l, i) =>
              hover.values[i] === null ? null : (
                <div key={l.name} className="flex items-center justify-between gap-3">
                  <span className="flex items-center gap-1.5 text-muted">
                    <span aria-hidden className="inline-block h-0.5 w-3 rounded" style={{ background: `var(--series-${(i % 6) + 1})` }} />
                    {lines.length > 1 ? l.name : "Değer"}
                  </span>
                  <span className="tabular font-medium text-ink">{formatter(hover.values[i] as number)}</span>
                </div>
              ),
            )}
          </div>
        )}
      </div>
    </figure>
  );
}
