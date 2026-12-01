"use client";

import { createBrowserClient } from "@supabase/ssr";
import type { SupabaseClient } from "@supabase/supabase-js";

/**
 * The signed-in visitor's Supabase client, in the browser. It uses the PUBLIC
 * key; Row Level Security limits a signed-in person to their own saves and
 * follows (db/migrations/0002). The session lives in cookies set by
 * /auth/callback and is refreshed automatically.
 */
let client: SupabaseClient | null = null;

export function authConfigured(): boolean {
  return Boolean(process.env.NEXT_PUBLIC_SUPABASE_URL && process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY);
}

export function supabaseBrowser(): SupabaseClient {
  client ??= createBrowserClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL ?? "",
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY ?? "",
  );
  return client;
}

/** Only same-site paths may be used after sign-in (no open redirects). */
export function safeNext(next: string | null | undefined, fallback = "/en/me"): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.includes("\\")) return fallback;
  return next;
}
