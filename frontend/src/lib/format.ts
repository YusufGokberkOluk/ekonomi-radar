/** Türkçe sayı, tarih ve cümle biçimlendirme. */

import type { Horizon, Level, Move } from "./api";

const MINUS = "−";

function nf(digits: number) {
  return new Intl.NumberFormat("tr-TR", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

function autoDigits(v: number): number {
  const a = Math.abs(v);
  if (a >= 1000) return 0;
  if (a >= 1) return 2;
  return 4;
}

export function formatNumber(v: number, digits?: number): string {
  const text = nf(digits ?? autoDigits(v)).format(Math.abs(v));
  return v < 0 ? MINUS + text : text;
}

const UNIT: Record<string, { prefix?: string; suffix?: string }> = {
  usd: { prefix: "$" },
  try: { prefix: "₺" },
  jpy: { prefix: "¥" },
  yuzde: { prefix: "%" },
  milyar_usd: { prefix: "$", suffix: " mlr" },
};

export function formatValue(v: number | null | undefined, unit: string): string {
  if (v === null || v === undefined) return "—";
  const u = UNIT[unit] ?? {};
  const digits = unit === "yuzde" ? 2 : unit === "milyar_usd" ? 1 : undefined;
  const num = formatNumber(v, digits);
  if (num.startsWith(MINUS)) return MINUS + (u.prefix ?? "") + num.slice(1) + (u.suffix ?? "");
  return (u.prefix ?? "") + num + (u.suffix ?? "");
}

/** Değişim: yüzdede "−%13,9", baz puanda "+25 bp". */
export function formatChange(change: number | null | undefined, unit: "%" | "bp", digits?: number): string {
  if (change === null || change === undefined) return "—";
  const sign = change > 0 ? "+" : change < 0 ? MINUS : "";
  if (unit === "bp") return `${sign}${nf(digits ?? 0).format(Math.abs(change))} bp`;
  const d = digits ?? (Math.abs(change) >= 100 ? 0 : Math.abs(change) >= 10 ? 1 : 2);
  return `${sign}%${nf(d).format(Math.abs(change))}`;
}

export function formatZ(z: number | null): string {
  return z === null ? "—" : (z > 0 ? "+" : z < 0 ? MINUS : "") + nf(1).format(Math.abs(z)) + "σ";
}

const dateFmt = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const dateLong = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
const dateTimeFmt = new Intl.DateTimeFormat("tr-TR", {
  day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Europe/Istanbul",
});

function parseDay(iso: string) {
  return new Date(iso.length === 10 ? `${iso}T00:00:00Z` : iso);
}

export function formatDate(iso: string | null | undefined, long = false): string {
  if (!iso) return "—";
  return (long ? dateLong : dateFmt).format(parseDay(iso));
}

/** Backend UTC saatini saat dilimi bilgisi olmadan gönderir. */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  return dateTimeFmt.format(new Date(iso.endsWith("Z") ? iso : `${iso}Z`));
}

export const HORIZON_ADJ: Record<Horizon, string> = { "1G": "günlük", "1H": "haftalık", "1A": "aylık" };
export const HORIZON_LABEL: Record<Horizon, string> = { "1G": "1 gün", "1H": "1 hafta", "1A": "1 ay" };

export const LEVEL_LABEL: Record<Level, string> = {
  normal: "Normal",
  dikkat: "Dikkat çekici",
  sira_disi: "Sıra dışı",
  asiri: "Aşırı",
};

export const CATEGORY_LABEL: Record<string, string> = {
  borsa: "Borsalar",
  emtia: "Emtia",
  kur: "Kurlar",
  faiz: "Faizler",
  risk: "Risk ve stres",
  likidite: "Likidite",
  kripto: "Kripto",
};

/**
 * Bir hareketin tarihsel nadirliğini tek cümleyle anlatır.
 * Örn. "2017 yılından bu yana en büyük 10. günlük düşüş"
 */
export function raritySentence(m: Move): string | null {
  if (m.rank === null || m.change === 0) return null;
  const dir = m.change < 0 ? "düşüş" : "yükseliş";
  const adj = HORIZON_ADJ[m.horizon];
  const since = m.history_start ? m.history_start.slice(0, 4) : null;
  const sinceText = since ? `${since} yılından bu yana ` : "";
  if (m.rank <= 25) {
    return `${sinceText}en büyük ${m.rank === 1 ? "" : `${m.rank}. `}${adj} ${dir}`;
  }
  if (m.level && m.level !== "normal") {
    return `${sinceText}bundan büyük ${formatNumber(m.count_all, 0)} ${adj} ${dir} yaşandı`;
  }
  return null;
}

export function lastSeenSentence(m: Move): string | null {
  if (!m.last_seen || m.last_seen_change === null) return null;
  return `Bundan büyüğü en son ${formatDate(m.last_seen)} (${formatChange(m.last_seen_change, m.unit)})`;
}

/** Tarih geçmişi 10 yıldan uzunsa "son 10 yılda N kez" bilgisi anlamlıdır. */
export function recentCountSentence(m: Move): string | null {
  if (!m.history_start || m.rank === null || m.rank > 200) return null;
  const years = (Date.parse(m.date) - Date.parse(m.history_start)) / (365.25 * 864e5);
  if (years <= m.recent_years + 1) return null;
  if (m.count_recent === 0) return `Son ${m.recent_years} yılın en büyüğü`;
  return `Son ${m.recent_years} yılda bundan büyüğü ${m.count_recent} kez`;
}

export const NEWS_CATEGORY_LABEL: Record<string, string> = {
  ekonomi: "Ekonomi",
  kripto: "Kripto",
  doviz: "Döviz",
  emtia: "Emtia",
  borsa: "Borsa",
  faiz: "Faiz",
  piyasalar: "Piyasalar",
};

const clockFmt = new Intl.DateTimeFormat("tr-TR", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Istanbul" });
const dayMonthFmt = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "short", timeZone: "Europe/Istanbul" });

function utc(iso: string) {
  return new Date(iso.endsWith("Z") ? iso : `${iso}Z`);
}

/** Haber saati: "14:05" (bugün) ya da "12 Ara" */
export function newsClock(iso: string, now: number): string {
  const d = utc(iso);
  const sameDay = dayMonthFmt.format(d) === dayMonthFmt.format(new Date(now));
  return sameDay ? clockFmt.format(d) : dayMonthFmt.format(d);
}

/** Göreli zaman: "az önce", "12 dk önce", "3 sa önce", "dün", "12 Ara" */
export function timeAgo(iso: string, now: number): string {
  const minutes = Math.round((now - utc(iso).getTime()) / 60000);
  if (minutes < 1) return "az önce";
  if (minutes < 60) return `${minutes} dk önce`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} sa önce`;
  if (hours < 48) return "dün";
  return dayMonthFmt.format(utc(iso));
}

const fullDateFmt = new Intl.DateTimeFormat("tr-TR", {
  weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "Europe/Istanbul",
});
export function todayLong(now: number): string {
  return fullDateFmt.format(new Date(now));
}

/** Kısa piyasa adları (bant ve etiketler için) */
export const SHORT_NAME: Record<string, string> = {
  SP500: "S&P 500", NASDAQ: "Nasdaq", BIST100: "BIST 100", BIST100USD: "BIST 100 ($)", DAX: "DAX",
  NIKKEI: "Nikkei", SHANGHAI: "Şanghay", GOLD: "Altın (ons)", SILVER: "Gümüş", BRENT: "Brent",
  COPPER: "Bakır", NATGAS: "Doğal gaz", DXY: "Dolar endeksi", EURUSD: "Euro/Dolar", USDTRY: "Dolar/TL",
  USDJPY: "Dolar/Yen", FEDFUNDS: "Fed faizi", US2Y: "ABD 2Y", US10Y: "ABD 10Y", US10Y2Y: "10Y−2Y",
  REAL10Y: "Reel faiz", VIX: "VIX", MOVE: "MOVE", HYSPREAD: "HY farkı", FEDBS: "Fed bilançosu",
  M2: "M2", STABLES: "Stablecoin", BTC: "Bitcoin", ETH: "Ethereum", BTCFUND: "BTC fonlama",
};
