import { describe, expect, it } from "vitest";
import { jsonLdText, placeJsonLd, titleJsonLd } from "@/lib/structuredData";
import { clip } from "@/lib/shareCard";
import type { PlaceDetail, ProductionDetail, TrailStop } from "@/lib/explore";

const place: PlaceDetail = {
  id: 7, name: "Marine Drive", city: "Mumbai", country: "India", lat: 18.94, lon: 72.82,
  precision: "spot", wikidata_qid: "Q1373375", source_url: null, photo: null, productions: [], nearby: [],
};
const prod: ProductionDetail = {
  id: 3, title: "Dil Chahta Hai", type: "film", year: 2001, poster_url: null, imdb_id: "tt0292490",
  wikidata_qid: "javascript:alert(1)", youtube_id: null, source_url: null, people: [],
};
const stop = (id: number, name: string): TrailStop => ({ place_id: id, place_name: name, city: "Mumbai", country: "India", lat: 19, lon: 72.8 });

describe("structured data", () => {
  it("describes a spot with its place, coordinates and films", () => {
    const d = placeJsonLd(place, "https://x/en/place/7-marine-drive", [{ title: "Film A", url: "https://x/en/title/1-film-a" }]);
    expect(d["@type"]).toBe("TouristAttraction");
    expect(d.geo).toEqual({ "@type": "GeoCoordinates", latitude: 18.94, longitude: 72.82 });
    expect(d.sameAs).toEqual(["https://www.wikidata.org/wiki/Q1373375"]);
    expect((d.subjectOf as unknown[]).length).toBe(1);
  });

  it("describes a film with its spots once each, and drops ids that aren't ids", () => {
    const d = titleJsonLd(prod, "https://x/en/title/3", [stop(1, "A"), stop(1, "A"), stop(2, "B")], (s) => `https://x/p/${s.place_id}`);
    expect(d["@type"]).toBe("Movie");
    expect(d.datePublished).toBe("2001");
    expect(d.sameAs).toEqual(["https://www.imdb.com/title/tt0292490/"]);
    expect((d.contentLocation as { name: string }[]).map((p) => p.name)).toEqual(["A", "B"]);
  });

  it("can't be broken out of its script tag", () => {
    const text = jsonLdText(placeJsonLd({ ...place, name: "</script><script>alert(1)</script>" }, "u", []));
    expect(text).not.toContain("</script>");
    expect(JSON.parse(text).name).toBe("</script><script>alert(1)</script>");
  });
});

describe("share card text", () => {
  it("keeps short text and cuts long text on a word", () => {
    expect(clip("Marine Drive", 20)).toBe("Marine Drive");
    expect(clip("Chhatrapati Shivaji Maharaj Vastu Sangrahalaya museum", 30)).toBe("Chhatrapati Shivaji Maharaj…");
  });
});
