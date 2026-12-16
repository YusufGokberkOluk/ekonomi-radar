import Link from "next/link";

export default function NotFound() {
  return (
    <div className="py-16 text-center">
      <h1 className="text-2xl font-semibold">Sayfa bulunamadı</h1>
      <p className="mt-2 text-muted">Aradığınız gösterge ya da olay kayıtlı değil.</p>
      <Link href="/" className="mt-4 inline-block text-accent hover:underline">Ana sayfaya dön</Link>
    </div>
  );
}
