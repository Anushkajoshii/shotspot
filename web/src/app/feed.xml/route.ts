import { atomFeed } from "@/lib/atom";
import { SITE_URL } from "@/lib/site";
import { getFeed } from "@/lib/supabase";

export const revalidate = 3600;

/** /feed.xml: the last 30 days of additions, for feed readers. */
export async function GET() {
  const items = (await getFeed(30)) ?? [];
  return new Response(atomFeed(items, SITE_URL), {
    headers: { "Content-Type": "application/atom+xml; charset=utf-8", "Cache-Control": "public, max-age=3600" },
  });
}
