import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { Feed } from "@/components/Feed";
import { availableFilters, cleanFeed, diversify, mapUrl, type FeedItem } from "@/lib/feed";
import en from "@/i18n/dictionaries/en.json";
import hi from "@/i18n/dictionaries/hi.json";
import robots from "@/app/robots";
import sitemap from "@/app/sitemap";

function item(over: Partial<FeedItem> = {}): FeedItem {
  return {
    item_kind: "shot",
    item_id: 1,
    title: "Film A",
    subtitle: "Gateway of India, Mumbai",
    production_type: "film",
    place_id: 1,
    production_id: 1,
    lat: 18.922,
    lon: 72.8347,
    poster_url: null,
    added_at: "2026-11-30T10:00:00Z",
    source: "wikidata",
    source_url: "https://www.wikidata.org/wiki/Q1",
    ...over,
  };
}

// The sitemap reads the database on the server; in tests we are the server.
vi.mock("server-only", () => ({}));

const text = { ...en.feed, types: en.types };

afterEach(cleanup);

describe("feed data", () => {
  it("keeps well-formed rows and drops anything odd", () => {
    const rows = [
      item(),
      { ...item({ item_id: 2 }), item_kind: "user" },
      { ...item({ item_id: 3 }), title: "" },
      { ...item({ item_id: 4 }), source_url: "javascript:alert(1)" },
      { ...item({ item_id: 5 }), poster_url: "http://insecure.example/p.jpg" },
      { ...item({ item_id: 6 }), added_at: "not a date" },
      null,
      "text",
    ];
    expect(cleanFeed(rows).map((r) => r.item_id)).toEqual([1]);
    expect(cleanFeed({ error: "x" })).toEqual([]);
  });

  it("spreads items across places, keeping each place's order", () => {
    const a = (id: number) => item({ item_id: id, subtitle: "Seoul, South Korea" });
    const b = (id: number) => item({ item_id: id, subtitle: "Mumbai, India" });
    const out = diversify([a(1), a(2), a(3), b(4), b(5)]);
    expect(out.map((i) => i.item_id)).toEqual([1, 4, 2, 5, 3]);
  });

  it("offers only filters that would show something", () => {
    const items = [item(), item({ item_id: 2, item_kind: "place", production_type: null })];
    expect(availableFilters(items)).toEqual(["all", "film", "place"]);
  });

  it("links to the map only when there are coordinates", () => {
    expect(mapUrl(item())).toBe("https://www.openstreetmap.org/?mlat=18.92200&mlon=72.83470#map=15/18.92200/72.83470");
    expect(mapUrl(item({ lat: null, lon: null }))).toBeNull();
  });
});

describe("feed section", () => {
  it("shows cards with badges, and filters them", () => {
    const items = [
      item(),
      item({ item_id: 2, title: "Series B", production_type: "series", subtitle: "Seoul, South Korea" }),
    ];
    render(<Feed items={items} text={text} lang="en" />);
    expect(screen.getByRole("heading", { name: "New on ShotSpot" })).toBeTruthy();
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(screen.getAllByText("Filmed here")).toHaveLength(2);

    const chips = screen.getByRole("group", { name: en.feed.filtersLabel });
    fireEvent.click(within(chips).getByRole("button", { name: "Series" }));
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
    expect(screen.getByText("Series B")).toBeTruthy();
    expect(within(chips).getByRole("button", { name: "Series" }).getAttribute("aria-pressed")).toBe("true");
  });

  it("shows 24 at a time", () => {
    const items = Array.from({ length: 30 }, (_, i) => item({ item_id: i, subtitle: `Place ${i}` }));
    render(<Feed items={items} text={text} lang="en" />);
    expect(screen.getAllByRole("listitem")).toHaveLength(24);
    fireEvent.click(screen.getByRole("button", { name: en.feed.showMore }));
    expect(screen.getAllByRole("listitem")).toHaveLength(30);
    expect(screen.queryByRole("button", { name: en.feed.showMore })).toBeNull();
  });

  it("opens outside links safely", () => {
    render(<Feed items={[item()]} text={text} lang="en" />);
    const outside = screen.getAllByRole("link").filter((l) => !l.getAttribute("href")!.startsWith("/"));
    expect(outside.length).toBe(2); // Map and Source
    for (const link of outside) {
      expect(link.getAttribute("rel")).toBe("noopener noreferrer");
      expect(link.getAttribute("href")).toMatch(/^https:\/\//);
    }
  });

  it("says so when the feed is unavailable or empty", () => {
    const { rerender } = render(<Feed items={null} text={text} lang="en" />);
    expect(screen.getByText(en.feed.unavailable)).toBeTruthy();
    rerender(<Feed items={[]} text={text} lang="en" />);
    expect(screen.getByText(en.feed.empty)).toBeTruthy();
  });

  it("works in Hindi", () => {
    render(<Feed items={[item()]} text={{ ...hi.feed, types: hi.types }} lang="hi" />);
    expect(screen.getByRole("heading", { name: hi.feed.title })).toBeTruthy();
    expect(screen.getByText(hi.feed.kinds.shot)).toBeTruthy();
  });
});

describe("search engine files", () => {
  it("robots.txt allows the site and names the sitemap", () => {
    const r = robots();
    expect(r.sitemap).toMatch(/\/sitemap\.xml$/);
    expect(r.rules).toEqual([{ userAgent: "*", allow: "/" }]);
  });

  it("the sitemap lists every page in both languages (database unreachable: fixed pages only)", async () => {
    const urls = (await sitemap()).map((e) => new URL(e.url).pathname);
    expect(urls.sort()).toEqual(["/en", "/en/add", "/en/camera", "/en/explore", "/en/near", "/en/privacy", "/en/wrapped", "/hi", "/hi/add", "/hi/camera", "/hi/explore", "/hi/near", "/hi/privacy", "/hi/wrapped"]);
  });
});

describe("posters and credits", () => {
  it("shows a small TMDB poster when there is one, a letter tile otherwise", () => {
    const { container } = render(
      <Feed
        items={[
          item({ poster_url: "https://image.tmdb.org/t/p/w342/p.jpg" }),
          item({ item_id: 2, title: "Zed", subtitle: "Elsewhere" }),
        ]}
        text={text}
        lang="en"
      />,
    );
    const imgs = container.querySelectorAll("img");
    expect(imgs).toHaveLength(1);
    expect(imgs[0].getAttribute("src")).toBe("https://image.tmdb.org/t/p/w154/p.jpg");
    expect(screen.getByText("Z")).toBeTruthy();
  });

  it("the footer carries TMDB's notice in both languages", () => {
    expect(en.footer.tmdb).toBe("This product uses the TMDB API but is not endorsed or certified by TMDB.");
    expect(hi.footer.tmdb).toBe(en.footer.tmdb);
    expect(en.footer.data).toContain("TMDB");
    expect(hi.footer.data).toContain("TMDB");
  });
});

describe("feed cards link to the Explore pages", () => {
  it("title goes to the film, place line to the place", () => {
    render(<Feed items={[item({ production_id: 7, place_id: 9 })]} text={text} lang="en" />);
    expect(screen.getByRole("link", { name: "Film A" }).getAttribute("href")).toBe("/en/title/7-film-a");
    expect(screen.getByRole("link", { name: "Gateway of India, Mumbai" }).getAttribute("href")).toBe(
      "/en/place/9-gateway-of-india",
    );
  });

  it("a new place links to its own page", () => {
    render(
      <Feed
        items={[item({ item_kind: "place", title: "Hawa Mahal", production_id: null, production_type: null, place_id: 3 })]}
        text={text}
        lang="hi"
      />,
    );
    expect(screen.getByRole("link", { name: "Hawa Mahal" }).getAttribute("href")).toBe("/hi/place/3-hawa-mahal");
  });
});
