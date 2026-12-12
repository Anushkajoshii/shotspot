import { NextResponse, type NextRequest } from "next/server";
import { defaultLocale, isLocale } from "@/i18n/config";
import { tmdbImages } from "@/lib/explore";
import { TURNSTILE_ORIGIN, turnstileSiteKey } from "@/lib/turnstile";

/**
 * Runs before every page:
 *  1. Sends visitors without /en in the URL to the English page. Old Hindi
 *     links (/hi/...) go to the same page in English.
 *  2. Sets a strict Content-Security-Policy with a fresh random nonce, so the
 *     browser only runs scripts that came from ShotSpot itself.
 */
export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const first = pathname.split("/")[1] ?? "";

  if (first === "hi") {
    const url = request.nextUrl.clone();
    url.pathname = `/${defaultLocale}${pathname.slice(3)}`;
    return NextResponse.redirect(url, 308);
  }
  if (!isLocale(first)) {
    const url = request.nextUrl.clone();
    url.pathname = `/${defaultLocale}${pathname === "/" ? "" : pathname}`;
    return NextResponse.redirect(url);
  }

  const nonce = Buffer.from(crypto.randomUUID()).toString("base64");
  const csp = contentSecurityPolicy(nonce, process.env.NODE_ENV === "development");

  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set("Content-Security-Policy", csp);

  const response = NextResponse.next({ request: { headers: requestHeaders } });
  response.headers.set("Content-Security-Policy", csp);
  return response;
}

export function contentSecurityPolicy(nonce: string, isDev = false): string {
  const api = process.env.NEXT_PUBLIC_SHOTSPOT_API ?? "http://localhost:7860";
  const apiOrigin = safeOrigin(api);
  // Sign-in, bucket list and follows talk to Supabase from the browser.
  const supabaseOrigin = safeOrigin(process.env.NEXT_PUBLIC_SUPABASE_URL ?? "");
  const directives: Record<string, string[]> = {
    "default-src": ["'self'"],
    "script-src": ["'self'", `'nonce-${nonce}'`, "'strict-dynamic'", ...(isDev ? ["'unsafe-eval'"] : [])],
    // Inline style attributes are set by the map library; no inline <style> needs to run code.
    "style-src": ["'self'", "'unsafe-inline'"],
    "img-src": ["'self'", "blob:", "data:", "https://upload.wikimedia.org", "https://thumb.wikimedia.org", "https://tiles.openfreemap.org", ...(tmdbImages() ? ["https://image.tmdb.org"] : []), "https://i.ytimg.com"],
    "font-src": ["'self'"],
    "connect-src": ["'self'", apiOrigin, supabaseOrigin, "https://tiles.openfreemap.org", ...(isDev ? ["ws:"] : [])],
    "worker-src": ["'self'", "blob:"],
    // Only YouTube's privacy-enhanced player may be embedded (Play the scene).
    // Turnstile's check runs in a Cloudflare frame, only when its site key is set (ADR-033).
    "frame-src": ["https://www.youtube-nocookie.com", ...(turnstileSiteKey() ? [TURNSTILE_ORIGIN] : [])],
    "object-src": ["'none'"],
    "base-uri": ["'self'"],
    "form-action": ["'self'"],
    "frame-ancestors": ["'none'"],
  };
  const parts = Object.entries(directives).map(([k, v]) => `${k} ${v.filter(Boolean).join(" ")}`);
  if (!isDev) parts.push("upgrade-insecure-requests");
  return parts.join("; ");
}

function safeOrigin(url: string): string {
  try {
    return new URL(url).origin;
  } catch {
    return "";
  }
}

export const config = {
  matcher: [
    {
      // Pages only: skip Next internals, static files, and anything with a file extension.
      source: "/((?!api|auth/|_next/static|_next/image|favicon.ico|icons/|manifest.webmanifest|.*\\..*).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};
