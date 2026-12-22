import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import Ticker from "@/components/Ticker";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Ekonomi Radar · Piyasaların haberi, tarihiyle birlikte", template: "%s · Ekonomi Radar" },
  description:
    "Ekonomi haberleri ve piyasa hareketleri tarihsel bağlamıyla: ne kadar büyük, ne kadar nadir, başka neler oluyor.",
};

const NAV = [
  { href: "/", label: "Ana Sayfa" },
  { href: "/gundem", label: "Gündem" },
  { href: "/analiz", label: "Radar Analiz" },
  { href: "/gostergeler", label: "Piyasalar" },
  { href: "/olaylar", label: "Tarihi Krizler" },
  { href: "/tarih", label: "Tarihte Bir Gün" },
  { href: "/zincir", label: "Satoshi'nin Cüzdanı" },
];

function Logo() {
  return (
    <svg width="34" height="34" viewBox="0 0 20 20" aria-hidden className="shrink-0">
      <circle cx="10" cy="10" r="8.5" fill="none" stroke="currentColor" strokeWidth="1.4" />
      <circle cx="10" cy="10" r="5" fill="none" stroke="currentColor" strokeWidth="1.2" opacity="0.5" />
      <circle cx="10" cy="10" r="1.4" fill="currentColor" />
      <path d="M10 10 16.5 4.5" stroke="var(--accent)" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="tr" className="h-full antialiased">
      <body className="flex min-h-full flex-col">
        <header className="bg-surface">
          <div className="mx-auto max-w-7xl px-4">
            <div className="border-b border-line py-2">
              <Suspense fallback={<div className="h-4" />}>
                <Ticker />
              </Suspense>
            </div>
            <div className="flex flex-col items-center py-5 text-center">
              <Link href="/" className="flex items-center gap-3">
                <Logo />
                <span className="serif text-4xl font-bold tracking-tight md:text-5xl">Ekonomi Radar</span>
              </Link>
              <p className="mt-1 text-sm italic text-muted serif">Piyasaların haberi, tarihiyle birlikte</p>
            </div>
            <nav className="rule-double border-b border-line">
              <ul className="no-scrollbar flex justify-start gap-x-6 overflow-x-auto py-2.5 text-sm font-semibold md:justify-center">
                {NAV.map((n) => (
                  <li key={n.href} className="shrink-0">
                    <Link href={n.href} className="hover:text-accent">{n.label}</Link>
                  </li>
                ))}
              </ul>
            </nav>
          </div>
        </header>
        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6">{children}</main>
        <footer className="mt-10 border-t-2 border-ink bg-surface text-xs text-muted">
          <div className="mx-auto grid max-w-7xl gap-4 px-4 py-6 md:grid-cols-3">
            <div>
              <div className="serif text-lg font-bold text-ink">Ekonomi Radar</div>
              <p className="mt-1">Piyasa hareketlerini tarihsel bağlamıyla gösteren kişisel bir proje.</p>
            </div>
            <p>
              Haberler Bloomberg HT, TRT Haber, Dünya, Habertürk, NTV ve Google Haberler akışlarından alınır; başlık ve kısa
              özet gösterilir, haberin tamamı yayıncının sitesindedir. Piyasa verisi: Yahoo Finance, FRED, Binance,
              DefiLlama, blockstream.info, mempool.space.
            </p>
            <p>
              &ldquo;Radar analiz&rdquo; metinleri verilerden otomatik üretilir ve neden tahmini yapmaz. Bu site bilgilendirme
              amaçlıdır, yatırım tavsiyesi değildir.
            </p>
          </div>
        </footer>
      </body>
    </html>
  );
}
