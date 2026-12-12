import type { FeedItem } from "./feed";
import { placePath, titlePath } from "./explore";

/** The changelog as an Atom feed (build plan M20): what was added lately. */

const XML_ESCAPES: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&apos;" };
export const xml = (s: string) => s.replace(/[&<>"']/g, (c) => XML_ESCAPES[c]);

/** A page on ShotSpot for the item, or null when it has none. */
export function itemPath(item: FeedItem): string | null {
  if (item.production_id) return titlePath("en", item.production_id, item.title);
  if (item.place_id) return placePath("en", item.place_id, item.title);
  return null;
}

const KIND: Record<FeedItem["item_kind"], string> = {
  place: "New spot",
  production: "New title",
  shot: "New filming link",
  event: "New event",
};

export function atomFeed(items: FeedItem[], site: string, now = new Date()): string {
  const updated = items.reduce((t, i) => (i.added_at > t ? i.added_at : t), "") || now.toISOString();
  const entries = items
    .slice(0, 100)
    .map((i) => {
      const path = itemPath(i);
      const url = path ? `${site}${path}` : `${site}/en`;
      const date = Number.isNaN(Date.parse(i.added_at)) ? now.toISOString() : new Date(i.added_at).toISOString();
      return [
        "  <entry>",
        `    <id>${xml(`${site}/feed/${i.item_kind}/${i.item_id}`)}</id>`,
        `    <title>${xml(`${KIND[i.item_kind]}: ${i.title}`)}</title>`,
        `    <link href="${xml(url)}"/>`,
        `    <updated>${date}</updated>`,
        i.subtitle ? `    <summary>${xml(i.subtitle)}</summary>` : null,
        "  </entry>",
      ]
        .filter(Boolean)
        .join("\n");
    })
    .join("\n");
  return `<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <id>${xml(`${site}/feed.xml`)}</id>
  <title>New on ShotSpot</title>
  <subtitle>Mumbai filming spots and titles, as they're added</subtitle>
  <link rel="self" href="${xml(`${site}/feed.xml`)}"/>
  <link href="${xml(`${site}/en`)}"/>
  <updated>${new Date(updated).toISOString()}</updated>
  <author><name>ShotSpot</name></author>
${entries}
</feed>
`;
}
