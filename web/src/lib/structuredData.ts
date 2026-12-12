import type { PlaceDetail, ProductionDetail, TrailStop } from "./explore";

/**
 * schema.org data for search engines (build plan M18). Only facts the page
 * already shows, and only links checked by the page itself.
 */
type Json = Record<string, unknown>;

const WIKIDATA_QID = /^Q\d+$/;
const IMDB_ID = /^tt\d{5,10}$/;

export function placeJsonLd(place: PlaceDetail, url: string, films: { title: string; url: string }[]): Json {
  const sameAs = place.wikidata_qid && WIKIDATA_QID.test(place.wikidata_qid)
    ? [`https://www.wikidata.org/wiki/${place.wikidata_qid}`]
    : undefined;
  return {
    "@context": "https://schema.org",
    "@type": "TouristAttraction",
    name: place.name,
    url,
    geo: { "@type": "GeoCoordinates", latitude: place.lat, longitude: place.lon },
    address: { "@type": "PostalAddress", addressLocality: place.city, addressCountry: place.country },
    ...(sameAs ? { sameAs } : {}),
    ...(films.length
      ? { subjectOf: films.slice(0, 25).map((f) => ({ "@type": "CreativeWork", name: f.title, url: f.url })) }
      : {}),
  };
}

export function titleJsonLd(prod: ProductionDetail, url: string, stops: TrailStop[], placeUrl: (s: TrailStop) => string): Json {
  const sameAs = [
    prod.imdb_id && IMDB_ID.test(prod.imdb_id) ? `https://www.imdb.com/title/${prod.imdb_id}/` : null,
    prod.wikidata_qid && WIKIDATA_QID.test(prod.wikidata_qid) ? `https://www.wikidata.org/wiki/${prod.wikidata_qid}` : null,
  ].filter((x): x is string => !!x);
  const seen = new Set<number>();
  const places = stops.filter((s) => !seen.has(s.place_id) && seen.add(s.place_id)).slice(0, 50);
  return {
    "@context": "https://schema.org",
    "@type": prod.type === "film" ? "Movie" : prod.type === "series" ? "TVSeries" : "CreativeWork",
    name: prod.title,
    url,
    ...(prod.year ? { datePublished: String(prod.year) } : {}),
    ...(sameAs.length ? { sameAs } : {}),
    ...(places.length
      ? {
          contentLocation: places.map((s) => ({
            "@type": "Place",
            name: s.place_name,
            url: placeUrl(s),
            geo: { "@type": "GeoCoordinates", latitude: s.lat, longitude: s.lon },
          })),
        }
      : {}),
  };
}

/** For a <script type="application/ld+json">: "<" escaped, so no text can close the tag. */
export function jsonLdText(data: Json): string {
  return JSON.stringify(data).replace(/</g, "\\u003c");
}
