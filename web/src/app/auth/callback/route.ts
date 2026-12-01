import { NextResponse } from "next/server";
import { cookies } from "next/headers";
import { createServerClient } from "@supabase/ssr";

/** Same-site paths only after sign-in, so this can't send people elsewhere. */
function safeNext(next: string | null): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.includes("\\")) return "/en/me";
  return next;
}

/**
 * The end of a sign-in: Supabase sends people back here with a one-time code
 * (from the email link or from Google). It's exchanged for a session, stored
 * in secure, http-only cookies, and the visitor goes on to `next`.
 */
export async function GET(request: Request) {
  const url = new URL(request.url);
  const code = url.searchParams.get("code");
  const next = safeNext(url.searchParams.get("next"));
  const lang = next.startsWith("/hi") ? "hi" : "en";
  if (!code) return NextResponse.redirect(new URL(`/${lang}/signin?error=link`, url.origin));

  const store = await cookies();
  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL ?? "",
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY ?? "",
    {
      cookies: {
        getAll: () => store.getAll(),
        setAll: (list) => list.forEach(({ name, value, options }) => store.set(name, value, options)),
      },
    },
  );
  const { error } = await supabase.auth.exchangeCodeForSession(code);
  if (error) return NextResponse.redirect(new URL(`/${lang}/signin?error=link`, url.origin));
  return NextResponse.redirect(new URL(next, url.origin));
}
