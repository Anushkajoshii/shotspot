import { describe, expect, it } from "vitest";
import { atomFeed, xml } from "@/lib/atom";
import type { FeedItem } from "@/lib/feed";

const item = (over: Partial<FeedItem>): FeedItem => ({
  item_kind: "place", item_id: 1, title: "Marine Drive", subtitle: "Mumbai", production_type: null,
  place_id: 7, production_id: null, lat: 18.9, lon: 72.8, poster_url: null,
  added_at: "2026-12-10T10:00:00Z", source: null, source_url: null, ...over,
});

describe("Atom changelog", () => {
  it("lists additions with links to their pages", () => {
    const feed = atomFeed([item({}), item({ item_kind: "production", item_id: 2, title: "Film A", production_id: 3, place_id: null })], "https://x");
    expect(feed).toContain('<feed xmlns="http://www.w3.org/2005/Atom">');
    expect(feed).toContain("<title>New spot: Marine Drive</title>");
    expect(feed).toContain('<link href="https://x/en/place/7-marine-drive"/>');
    expect(feed).toContain('<link href="https://x/en/title/3-film-a"/>');
    expect(feed).toContain("<updated>2026-12-10T10:00:00.000Z</updated>");
  });

  it("escapes every name, so a title can't break the XML", () => {
    expect(xml(`<a href="x">&'`)).toBe("&lt;a href=&quot;x&quot;&gt;&amp;&apos;");
    const feed = atomFeed([item({ title: "Tom & Jerry </title><script>" })], "https://x");
    expect(feed).toContain("New spot: Tom &amp; Jerry &lt;/title&gt;&lt;script&gt;");
    expect(feed).not.toContain("<script>");
  });

  it("is still a valid feed when nothing is new", () => {
    const feed = atomFeed([], "https://x", new Date("2026-12-12T00:00:00Z"));
    expect(feed).toContain("<updated>2026-12-12T00:00:00.000Z</updated>");
    expect(feed).not.toContain("<entry>");
  });
});
