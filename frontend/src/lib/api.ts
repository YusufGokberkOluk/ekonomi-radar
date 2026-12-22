/**
 * Backend (FastAPI) istemcisi ve veri tipleri.
 * Tipler backend/app/api.py içindeki Pydantic şemalarıyla birebir aynıdır.
 * Sadece sunucu bileşenlerinde kullanılır; API adresi tarayıcıya açılmaz.
 */

import { cache } from "react";

const API_URL = process.env.API_URL ?? "http://localhost:8000";

export type Horizon = "1G" | "1H" | "1A";
export type Level = "normal" | "dikkat" | "sira_disi" | "asiri";
export type Tone = "olumlu" | "notr" | "olumsuz";

export type Move = {
  horizon: Horizon;
  label: string;
  date: string;
  change: number;
  unit: "%" | "bp";
  z: number | null;
  level: Level | null;
  rank: number | null;
  count_all: number;
  count_recent: number;
  recent_years: number;
  last_seen: string | null;
  last_seen_change: number | null;
  percentile: number | null;
  history_start: string | null;
};

export type OverviewItem = {
  code: string;
  name: string;
  category: string;
  unit: string;
  frequency: "gunluk" | "haftalik" | "aylik";
  description: string;
  last_date: string | null;
  last_value: number | null;
  score: number | null;
  score_horizon: Horizon | null;
  level: Level | null;
  moves: Move[];
  recent_peak: Move | null;
  last_error: string | null;
};

export type SnapshotItem = OverviewItem & {
  after_change: number | null;
  after_days: number;
  change_unit: "%" | "bp";
};

export type Point = { date: string; value: number };
export type Series = { code: string; name: string; unit: string; points: Point[] };

export type HistoricalMoves = {
  code: string;
  name: string;
  horizon: Horizon;
  direction: "down" | "up";
  unit: "%" | "bp";
  forward_days: number;
  moves: { date: string; change: number; value: number; after_change: number | null }[];
};

export type Pillar = {
  key: string;
  title: string;
  status: string;
  tone: Tone;
  summary: string;
  facts: { label: string; value: string }[];
  codes: string[];
};
export type BigPicture = { overall: string; counts: Record<Tone, number>; pillars: Pillar[] };

export type CalendarEvent = {
  date: string;
  title: string;
  kind: "merkez_bankasi" | "veri";
  country: string;
  code: string;
  note: string;
  source: string;
};
export type Calendar = { start: string; end: string; events: CalendarEvent[]; warning: string | null };

export type EventInfo = {
  slug: string;
  date: string;
  title: string;
  summary: string;
  tags: string[];
  focus: string[];
};
export type ChartSeries = { code: string; name: string; mode: "endeks" | "bp"; points: Point[] };
export type EventDetail = { event: EventInfo; snapshot: SnapshotItem[]; chart: ChartSeries[] };
export type Snapshot = { date: string; items: SnapshotItem[] };

export type Genesis = {
  address: string;
  balance_btc: number;
  received_btc: number;
  tx_count: number;
  outgoing_count: number;
  satoshi_moved: boolean;
  pending_tx_count: number;
  recent: { txid: string | null; confirmed: boolean; block_time: number | null; direction: "giris" | "cikis"; btc: number }[];
  explorer_url: string;
  updated_at: string;
};

export type Summary = {
  available: boolean;
  text: string | null;
  data_date: string | null;
  model: string | null;
  created_at: string | null;
  reason: string | null;
};

export type NewsCategory = "ekonomi" | "kripto" | "doviz" | "emtia" | "borsa" | "faiz" | "piyasalar";

export type NewsItem = {
  id: number;
  source: string;
  source_name: string;
  category: NewsCategory;
  title: string;
  summary: string;
  link: string;
  image: string | null;
  /** UTC, saat dilimi bilgisi olmadan */
  published_at: string;
  /** Haberde geçen gösterge kodları */
  tags: string[];
};
export type NewsList = { items: NewsItem[]; refreshed_at: string | null; errors: Record<string, string> };

export type Story = {
  slug: string;
  code: string;
  name: string;
  category: string;
  kicker: string;
  headline: string;
  dek: string;
  date: string;
  level: Level;
  z: number | null;
  horizon: Horizon;
  change: number;
  unit: "%" | "bp";
  value: number | null;
  value_unit: string;
  body: string[];
  facts: { label: string; value: string }[];
  similar: {
    count: number;
    up: number;
    down: number;
    median_after: number;
    forward_days: number;
    unit: "%" | "bp";
    items: { date: string; change: number; after_change: number }[];
  } | null;
  co_movers: { code: string; name: string; change: number; unit: "%" | "bp"; z: number; horizon: Horizon }[];
  related: string[];
  pillar: Pillar | null;
  spark: [string, number][];
};

export type Meta = {
  categories: Record<string, string>;
  data_version: string;
  indicator_count: number;
  observation_count: number;
  last_fetched_at: string | null;
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

// Ücretsiz plandaki backend uykudan 30-60 saniyede uyanıyor; sınır bundan kısa olmamalı.
const TIMEOUT_MS = 60_000;

// `signal` verilen fetch'i Next.js tekilleştirmez; aynı adres bir sayfada bir kez istensin diye cache().
const load = cache(async (path: string): Promise<unknown> => {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { signal: AbortSignal.timeout(TIMEOUT_MS) });
  } catch {
    throw new ApiError(0, `Veri servisine ulaşılamadı (${API_URL}). Backend çalışıyor mu?`);
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {}
    throw new ApiError(res.status, String(detail));
  }
  return res.json();
});

export async function api<T>(path: string): Promise<T> {
  return (await load(path)) as T;
}

/** Hata fırlatmak yerine sonucu ya da hata mesajını döndürür (sayfanın bir bölümü çökmesin diye). */
export async function tryApi<T>(path: string): Promise<{ data: T; error: null } | { data: null; error: ApiError }> {
  try {
    return { data: await api<T>(path), error: null };
  } catch (e) {
    return { data: null, error: e instanceof ApiError ? e : new ApiError(0, String(e)) };
  }
}
