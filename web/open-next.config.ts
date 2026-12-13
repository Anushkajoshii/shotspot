// Build settings for Cloudflare Workers (ADR-036). Vercel ignores this file.
// Pages that refresh on a timer (sitemap, feed, /model, /guess) keep their
// cached copy in Workers KV: free without a card, unlike R2.
import { defineCloudflareConfig } from "@opennextjs/cloudflare";
import kvIncrementalCache from "@opennextjs/cloudflare/overrides/incremental-cache/kv-incremental-cache";

export default defineCloudflareConfig({
  incrementalCache: kvIncrementalCache,
});
