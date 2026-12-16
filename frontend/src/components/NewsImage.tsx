"use client";

/**
 * Haber fotoğrafı. Görsel yayıncının sunucusundan gelir; yüklenemezse (silinmiş,
 * erişim engeli) boş bir kutu yerine sitenin kendi desenli yedek görseli gösterilir.
 */

import { useEffect, useRef, useState } from "react";

export default function NewsImage({
  src, alt, className = "", label, priority = false,
}: { src: string | null; alt: string; className?: string; label?: string; priority?: boolean }) {
  const [failed, setFailed] = useState(!src);
  const ref = useRef<HTMLImageElement>(null);

  // Görsel, React sayfaya bağlanmadan önce hata verdiyse onError kaçırılır; burada yakala.
  useEffect(() => {
    const img = ref.current;
    if (img && img.complete && img.naturalWidth === 0) setFailed(true);
  }, []);

  if (failed || !src) {
    return (
      <div className={`news-placeholder flex items-end p-3 ${className}`} aria-hidden>
        {label ? <span className="serif text-sm font-bold text-white/85">{label}</span> : null}
      </div>
    );
  }
  return (
    // Yayıncı CDN'lerinden gelen görseller; next/image optimizasyonu için alan adı listesi gerekmesin diye düz <img>.
    // eslint-disable-next-line @next/next/no-img-element
    <img
      ref={ref}
      src={src}
      alt={alt}
      loading={priority ? "eager" : "lazy"}
      fetchPriority={priority ? "high" : "auto"}
      decoding="async"
      referrerPolicy="no-referrer"
      onError={() => setFailed(true)}
      className={`bg-surface-2 object-cover ${className}`}
    />
  );
}
