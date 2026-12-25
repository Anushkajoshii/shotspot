import { afterEach, describe, expect, it, vi } from "vitest";
import {
  cityPath,
  coverage,
  formatDistance,
  idFromSlug,
  placePath,
  safeUrl,
  slugify,
  sortCities,
  starPath,
  titlePath,
  trailPoints,
} from "@/lib/explore";

describe("page addresses", () => {
  it("makes readable slugs", () => {
    expect(slugify("Gateway of India")).toBe("gateway-of-india");
    expect(slugify("Café Mondegar & Co.")).toBe("cafe-mondegar-co");
    expect(slugify("हवा महल")).toBe("");
    expect(slugify("a".repeat(80))).toHaveLength(60);
  });

  it("builds paths for every page type", () => {
    expect(placePath("en", 12, "Gateway of India")).toBe("/en/place/12-gateway-of-india");
    expect(titlePath("en", 5, "Squid Game")).toBe("/en/title/5-squid-game");
    expect(starPath("en", 9, "हवा")).toBe("/en/star/9");
    expect(cityPath("en", "Los Angeles")).toBe("/en/explore/los-angeles");
  });

  it("reads the id back, and rejects anything else", () => {
    expect(idFromSlug("12-gateway-of-india")).toBe(12);
    expect(idFromSlug("12")).toBe(12);
    expect(idFromSlug("12abc")).toBeNull();
    expect(idFromSlug("gateway")).toBeNull();
    expect(idFromSlug("0")).toBeNull();
    expect(idFromSlug("-1")).toBeNull();
    expect(idFromSlug("1".repeat(20))).toBeNull();
  });
});

describe("cities", () => {
  it("puts Mumbai first, then anything else by scenes", () => {
    const cities = [
      { city: "Los Angeles", shots: 2534 },
      { city: "Delhi", shots: 4 },
      { city: "Mumbai", shots: 51 },
    ];
    expect(sortCities(cities).map((c) => c.city)).toEqual(["Mumbai", "Los Angeles", "Delhi"]);
  });
});

describe("safety and formatting", () => {
  it("lets only https links through", () => {
    expect(safeUrl("https://upload.wikimedia.org/a.jpg")).toBe("https://upload.wikimedia.org/a.jpg");
    expect(safeUrl("http://example.com")).toBeNull();
    expect(safeUrl("javascript:alert(1)")).toBeNull();
    expect(safeUrl('https://x.org/"onerror=')).toBeNull();
    expect(safeUrl(null)).toBeNull();
  });

  it("groups trail stops by place", () => {
    const stop = (place_id: number) => ({ place_id, place_name: `P${place_id}`, city: "Seoul", country: "South Korea", lat: 1, lon: 2 });
    expect(trailPoints([stop(1), stop(2), stop(1)])).toEqual([
      { id: 1, name: "P1", lat: 1, lon: 2, count: 2 },
      { id: 2, name: "P2", lat: 1, lon: 2, count: 1 },
    ]);
  });

  it("formats distances", () => {
    expect(formatDistance(457)).toBe("460 m");
    expect(formatDistance(2831)).toBe("2.8 km");
    expect(formatDistance(25_000)).toBe("25 km");
    expect(formatDistance(10_020)).toBe("10 km");
  });
});

describe("roles", () => {
  it("translates each role of someone with several", async () => {
    const { roleLabel } = await import("@/components/ExploreParts");
    const en = (await import("@/i18n/dictionaries/en.json")).default;
    expect(roleLabel("actor, director", en)).toBe("Actor, Director");
    expect(roleLabel("producer", en)).toBe("producer");
  });
});

describe("posters", () => {
  it("accepts only TMDB poster links and picks the size", async () => {
    const { posterUrl } = await import("@/lib/explore");
    const url = "https://image.tmdb.org/t/p/w342/6WBeq4fCfn7AN0o21W9qNcRF2l9.jpg";
    expect(posterUrl(url)).toBe(url);
    expect(posterUrl(url, "w154")).toBe("https://image.tmdb.org/t/p/w154/6WBeq4fCfn7AN0o21W9qNcRF2l9.jpg");
    expect(posterUrl("https://evil.example/t/p/w342/a.jpg")).toBeNull();
    expect(posterUrl("https://image.tmdb.org/t/p/w342/../a.jpg")).toBeNull();
    expect(posterUrl(null)).toBeNull();
  });
});

describe("coverage", () => {
  it("uses the bands the Mumbai eval measured", () => {
    expect([12, 10, 9, 5, 4, 0].map(coverage)).toEqual(["known", "known", "some", "some", "few", "few"]);
  });
  it("says nothing for a place that hasn't been counted", () => {
    expect(coverage(null)).toBeNull();
    expect(coverage(undefined)).toBeNull();
    expect(coverage(Number.NaN)).toBeNull();
  });
});

describe("TMDB poster switch (ADR-026)", () => {
  afterEach(() => vi.unstubAllEnvs());

  it("shows TMDB posters by default, and none when switched off", async () => {
    const { posterUrl } = await import("@/lib/explore");
    const { contentSecurityPolicy } = await import("@/proxy");
    const url = "https://image.tmdb.org/t/p/w500/abc.jpg";
    expect(posterUrl(url)).toBe("https://image.tmdb.org/t/p/w342/abc.jpg");
    expect(contentSecurityPolicy("n")).toContain("https://image.tmdb.org");
    vi.stubEnv("NEXT_PUBLIC_TMDB_IMAGES", "off");
    expect(posterUrl(url)).toBeNull();
    expect(contentSecurityPolicy("n")).not.toContain("image.tmdb.org");
  });
});
