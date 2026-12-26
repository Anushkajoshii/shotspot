import { describe, expect, it, vi } from "vitest";
import type { CityPlace, ProductionRef } from "@/lib/explore";
import { filmMap, flight, gameData, searchMap, surprise } from "@/lib/filmMap";
import { repaint } from "@/lib/nightMap";

const film = (id: number, title: string, year: number | null = 2000): ProductionRef => ({ id, title, type: "film", year, poster_url: null });
const place = (place_id: number, name: string, productions: ProductionRef[], precision: CityPlace["precision"] = "spot"): CityPlace => ({
  place_id, name, city: "Mumbai", country: "India", lat: 19, lon: 72.8, precision, popularity: 1, productions,
});
const don = film(1, "Don", 1978);
const all = [
  place(10, "Mumbai", [film(3, "Court", 2014)], "city"),
  place(11, "Film City", [don]),
  place(12, "Marine Drive", [don, film(2, "Donald")]),
  place(13, "Afghan Church", []),
];
const data = filmMap(all, () => null);

describe("the filming map", () => {
  it("shows exact spots only, and remembers titles known just as Mumbai", () => {
    expect(data.places.map((p) => p.name)).toEqual(["Film City", "Marine Drive", "Afghan Church"]);
    expect(data.citywide).toEqual([3]);
  });

  it("uses every film of a place, not the 20 that explore_city lists", () => {
    const titles = Array.from({ length: 57 }, (_, i) => film(100 + i, `Film ${i}`)).map((f) => ({ ...f, poster_url: null }));
    const shots = titles.map((t) => ({ place_id: 11, production_id: t.id }));
    const full = filmMap(all, () => null, { shots: [...shots, shots[0]], titles });
    expect(full.places.find((p) => p.id === 11)?.films).toHaveLength(57);
    // Tables unreachable: the short lists still make a map.
    expect(filmMap(all, () => null, { shots: [], titles: [] })).toEqual(data);
  });

  it("finds films and places, exact names first, and nothing for blanks", () => {
    expect(searchMap(data, "don").map((h) => h.name)).toEqual(["Don", "Donald"]);
    expect(searchMap(data, "don")[0]).toMatchObject({ kind: "film", places: [11, 12] });
    expect(searchMap(data, "drive marine")[0]).toMatchObject({ kind: "place", id: 12 });
    expect(searchMap(data, "court")[0]).toMatchObject({ kind: "film", places: [] });
    for (const q of ["", "   ", "<script>", "zzz"]) expect(searchMap(data, q)).toEqual([]);
  });

  it("surprise tells of a place or a movie shot there, and doesn't repeat itself", () => {
    const kinds = new Set<string>();
    const seen: number[] = [];
    for (let i = 0; i < 200; i++) {
      const s = surprise(data.places, seen)!;
      expect(s.place.id).not.toBe(seen.at(-1));
      expect(s.place.films.length).toBeGreaterThan(0);
      if (s.film !== null) expect(s.place.films).toContain(s.film);
      kinds.add(s.film === null ? "place" : "movie");
      seen.push(s.place.id);
    }
    expect([...kinds].sort()).toEqual(["movie", "place"]);
    expect(surprise([])).toBeNull();
    expect(surprise([data.places[0]], [11])?.place.id).toBe(11); // the only one there is
  });

  it("each flight pulls out over the city, then lands close, within the map's limits", () => {
    for (const r of [0, 0.5, 0.999]) {
      const f = flight(() => r);
      expect(f.out).toBeGreaterThan(8);
      expect(f.out).toBeLessThan(10.5);
      expect(f.close).toBeGreaterThanOrEqual(14);
      expect(f.close).toBeLessThan(17);
    }
  });

  it("gives the game one clue per film with every right spot", () => {
    const { films } = gameData(data);
    expect(films.map((c) => [c.film?.title, c.spots.map((s) => s.name)])).toEqual([["Don", ["Film City", "Marine Drive"]], ["Donald", ["Marine Drive"]]]);
  });

  it("repaints the water and drops the missing wood pattern", () => {
    const style = { version: 8 as const, sources: {}, layers: [
      { id: "water", type: "fill" as const, source: "x", paint: { "fill-color": "#111" } },
      { id: "landcover_wood", type: "fill" as const, source: "x", paint: { "fill-pattern": "wood-pattern" } },
    ] };
    const [water, wood] = repaint(style).layers.map((l) => l.paint);
    expect(water).toEqual({ "fill-color": "#0c1b27" });
    expect(wood).toEqual({ "fill-color": "#26301f" });
  });
});

const getPlace = vi.fn();
vi.mock("@/lib/supabase", () => ({ getPlace: (id: number) => getPlace(id) }));

describe("GET /api/place", () => {
  it("only accepts a plain number, and returns only the credited photo", async () => {
    const { GET } = await import("@/app/api/place/route");
    const call = (id: string) => GET(new Request(`https://x.test/api/place?id=${encodeURIComponent(id)}`));
    for (const bad of ["", "0", "-1", "1;drop", "abc", "99999999999"]) expect((await call(bad)).status).toBe(400);
    expect(getPlace).not.toHaveBeenCalled();
    getPlace.mockResolvedValueOnce({ id: 5, photo: { url: "https://upload.wikimedia.org/a.jpg", author: "A", licence: "CC0", source_url: "javascript:alert(1)" }, productions: [1] });
    expect(await (await call("5")).json()).toEqual({ id: 5, photo: { url: "https://upload.wikimedia.org/a.jpg", author: "A", licence: "CC0", source: null } });
    getPlace.mockResolvedValueOnce(null);
    expect((await call("6")).status).toBe(404);
  });
});
