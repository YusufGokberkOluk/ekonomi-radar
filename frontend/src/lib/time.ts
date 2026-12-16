import { io } from "next/cache";

/**
 * İstek anının zamanı. Cache Components açıkken saat, sayfanın önceden üretilen
 * iskeletine gömülmesin diye `io()` sonrasında okunur (her istekte taze).
 */
export async function requestNow(): Promise<number> {
  await io();
  return Date.now();
}
