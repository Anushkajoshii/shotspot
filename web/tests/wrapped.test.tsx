import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import en from "@/i18n/dictionaries/en.json";
import { matchVisits, summarise, type WrappedPlace } from "@/lib/wrapped";

vi.mock("server-only", () => ({}));
const readPhotoDetails = vi.hoisted(() => vi.fn());
vi.mock("@/lib/exif", () => ({ readPhotoDetails }));
const db = vi.hoisted(() => ({ getCities: vi.fn(), getCityPlaces: vi.fn() }));
vi.mock("@/lib/supabase", () => db);

import { GET } from "@/app/api/wrapped-places/route";
import { Wrapped, cardLines } from "@/components/Wrapped";

const GATEWAY: WrappedPlace = { id: 1, name: "Gateway of India", city: "Mumbai", lat: 18.922, lon: 72.8347, precision: "spot", titles: ["Film A", "Film B"] };
const JUHU: WrappedPlace = { id: 2, name: "Juhu", city: "Mumbai", lat: 19.1, lon: 72.8333, precision: "area", titles: ["Slumdog Millionaire"] };
const HAWA: WrappedPlace = { id: 3, name: "Hawa Mahal", city: "Jaipur", lat: 26.9239, lon: 75.8267, precision: "spot", titles: ["Film A"] };
const PLACES = [GATEWAY, JUHU, HAWA];
const at = (lat: number, lon: number, iso?: string) => ({ lat, lon, taken: iso ? new Date(iso) : null });

describe("matching photos to spots", () => {
  it("counts photos near a spot (300 m) or in an area (1.5 km), once per spot", () => {
    const visits = matchVisits(
      [
        at(18.9221, 72.8348, "2024-03-02"), // at the Gateway
        at(18.9225, 72.835, "2023-12-31"), // ~60 m away: same spot, earlier
        at(18.9300, 72.8347), // ~900 m: too far for an exact spot
        at(19.105, 72.835), // ~600 m from Juhu's centre: inside the area
        at(26.9239, 75.8267, "2025-01-05"),
        at(40.7, -74.0), // New York: nothing near
      ],
      PLACES,
    );
    expect(visits.map((v) => [v.place.name, v.photos])).toEqual([
      ["Gateway of India", 2],
      ["Hawa Mahal", 1],
      ["Juhu", 1],
    ]);
    expect(visits[0].first?.getFullYear()).toBe(2023);
  });

  it("sums up cities, titles and years", () => {
    const s = summarise(matchVisits([at(18.9221, 72.8348, "2023-05-01"), at(26.9239, 75.8267, "2025-01-05")], PLACES));
    expect(s).toEqual({ spots: 2, cities: ["Mumbai", "Jaipur"], titles: ["Film A", "Film B"], topTitle: "Film A", years: [2023, 2025] });
    expect(summarise([])).toEqual({ spots: 0, cities: [], titles: [], topTitle: null, years: null });
  });

  it("puts the right words on the card", () => {
    const visits = matchVisits([at(18.9221, 72.8348, "2024-01-01")], PLACES);
    const card = cardLines(summarise(visits), visits, en.wrapped);
    expect(card.heading).toBe("My Filmy Travel Wrapped 2024");
    expect(card.big).toBe("1 filming spot");
    expect(card.lines).toEqual(["Gateway of India · Film A", "In Mumbai", "Most-visited title: Film A"]);
  });
});

describe("GET /api/wrapped-places", () => {
  it("lists only spots with a known location and titles", async () => {
    db.getCities.mockResolvedValue([{ city: "Mumbai" }]);
    db.getCityPlaces.mockResolvedValue([
      { place_id: 1, name: "Gateway of India", city: "Mumbai", lat: 18.922012345, lon: 72.8347, precision: "spot", productions: [{ title: "Film A" }] },
      { place_id: 9, name: "Mumbai", city: "Mumbai", lat: 19, lon: 72.8, precision: "city", productions: [{ title: "X" }] },
      { place_id: 8, name: "Empty Cafe", city: "Mumbai", lat: 19, lon: 72.8, precision: "spot", productions: [] },
    ]);
    const body = await (await GET()).json();
    expect(body.places).toEqual([{ id: 1, name: "Gateway of India", city: "Mumbai", lat: 18.92201, lon: 72.8347, precision: "spot", titles: ["Film A"] }]);
  });

  it("says unavailable when the database can't be reached", async () => {
    db.getCities.mockResolvedValue(null);
    expect((await GET()).status).toBe(503);
  });
});

describe("Wrapped page", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn().mockImplementation(async () => new Response(JSON.stringify({ places: PLACES })));
    vi.stubGlobal("fetch", fetchMock);
    HTMLCanvasElement.prototype.getContext = vi.fn(() => null) as never;
    HTMLCanvasElement.prototype.toBlob = vi.fn() as never;
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    readPhotoDetails.mockReset();
  });

  function choose(n: number) {
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    const files = Array.from({ length: n }, (_, i) => new File(["x"], `p${i}.jpg`, { type: "image/jpeg" }));
    fireEvent.change(input, { target: { files } });
  }

  it("reads photos on the device and never sends them or their locations", async () => {
    readPhotoDetails.mockResolvedValueOnce(at(18.9221, 72.8348, "2024-01-01")).mockResolvedValueOnce(null).mockResolvedValueOnce(at(26.9239, 75.8267));
    render(<Wrapped text={en.wrapped} lang="en" />);
    choose(3);
    expect(await screen.findByRole("link", { name: "Gateway of India" })).toBeTruthy();
    expect(screen.getByText("Photos read: 3 · with a location: 2")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Hawa Mahal" }).getAttribute("href")).toBe("/en/place/3-hawa-mahal");
    // The only request is for the public list of spots: no photos, no coordinates.
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/wrapped-places");
    expect(fetchMock.mock.calls[0][1]?.body).toBeUndefined();
  });

  it("explains photos without a location and trips with no known spots", async () => {
    readPhotoDetails.mockResolvedValue(null);
    render(<Wrapped text={en.wrapped} lang="en" />);
    choose(2);
    expect(await screen.findByText(en.wrapped.noGps)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: en.wrapped.again }));
    readPhotoDetails.mockResolvedValue(at(40.7, -74.0));
    choose(1);
    expect(await screen.findByText(en.wrapped.noVisits)).toBeTruthy();
  });

  it("says when the spot list can't be loaded", async () => {
    fetchMock.mockImplementation(async () => new Response("{}", { status: 503 }));
    render(<Wrapped text={en.wrapped} lang="en" />);
    choose(1);
    expect((await screen.findByRole("alert")).textContent).toBe(en.wrapped.unavailable);
    expect(readPhotoDetails).not.toHaveBeenCalled();
  });
});
