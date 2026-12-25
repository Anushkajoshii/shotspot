import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import en from "@/i18n/dictionaries/en.json";
import { clampRadius, roundCoord, type NearbyPlace } from "@/lib/explore";

vi.mock("server-only", () => ({}));
const getNearby = vi.fn();
vi.mock("@/lib/supabase", () => ({ getNearby: (...a: unknown[]) => getNearby(...a) }));
// The map needs a real browser; the list is what we test here.
vi.mock("@/components/TrailMapLazy", () => ({ TrailMapLazy: () => null }));

import { GET } from "@/app/api/nearby/route";
import { NearMe } from "@/components/NearMe";

function place(over: Partial<NearbyPlace>): NearbyPlace {
  return {
    place_id: 1, name: "Gateway of India", city: "Mumbai", country: "India", lat: 18.922, lon: 72.8347,
    precision: "spot", distance_m: 450, popularity: 10,
    productions: [{ id: 7, title: "Film A", type: "film", year: 2019, poster_url: null }],
    ...over,
  };
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  getNearby.mockReset();
});

function req(qs: string) {
  return GET(new Request(`https://x.test/api/nearby?${qs}`));
}

describe("GET /api/nearby", () => {
  it("rounds the location to about 100 m before searching", async () => {
    getNearby.mockResolvedValue([place({})]);
    const res = await req("lat=18.922149&lon=72.834712&r=5000");
    expect(res.status).toBe(200);
    expect(getNearby).toHaveBeenCalledWith(18.922, 72.835, 5000);
    expect((await res.json()).places).toHaveLength(1);
    expect(res.headers.get("Cache-Control")).toBe("no-store");
  });

  it("refuses a bad location and keeps the radius in bounds", async () => {
    for (const qs of ["", "lat=x&lon=1", "lat=91&lon=0", "lat=0&lon=181", "lat=1"]) {
      expect((await req(qs)).status).toBe(400);
    }
    getNearby.mockResolvedValue([]);
    await req("lat=1&lon=1&r=999999");
    expect(getNearby).toHaveBeenLastCalledWith(1, 1, 50_000);
    expect(clampRadius(10)).toBe(500);
    expect(roundCoord(-118.24371)).toBe(-118.244);
  });

  it("says unavailable when the database can't be reached", async () => {
    getNearby.mockResolvedValue(null);
    expect((await req("lat=1&lon=1")).status).toBe(503);
  });
});

describe("Near me page", () => {
  const text = en.near;

  it("asks for location only when tapped, then lists spots apart from city-level places", async () => {
    const getCurrentPosition = vi.fn((ok: PositionCallback) =>
      ok({ coords: { latitude: 18.9221, longitude: 72.8347 } } as GeolocationPosition),
    );
    vi.stubGlobal("navigator", { geolocation: { getCurrentPosition } });
    const fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ places: [place({}), place({ place_id: 2, name: "Mumbai", precision: "city", distance_m: 17000 })] })),
    );
    vi.stubGlobal("fetch", fetch);
    render(<NearMe text={text} lang="en" />);
    expect(getCurrentPosition).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: /Use my location/ }));
    expect(await screen.findByRole("heading", { name: text.spots })).toBeTruthy();
    expect(screen.getByRole("heading", { name: text.aroundCity })).toBeTruthy();
    expect(screen.getByText("450 m")).toBeTruthy(); // exact spot: distance shown
    expect(screen.queryByText("17.0 km")).toBeNull(); // city-level: no misleading distance
    expect(screen.getByRole("link", { name: "Gateway of India" }).getAttribute("href")).toBe("/en/place/1-gateway-of-india");
    expect(fetch.mock.calls[0][0]).toMatch(/^\/api\/nearby\?lat=18\.92210&lon=72\.83470&r=5000$/);
  });

  it("explains a refusal and offers cities instead", async () => {
    const getCurrentPosition = vi.fn((_ok: PositionCallback, fail: PositionErrorCallback) =>
      fail({ code: 1, PERMISSION_DENIED: 1 } as GeolocationPositionError),
    );
    vi.stubGlobal("navigator", { geolocation: { getCurrentPosition } });
    render(<NearMe text={text} lang="en" />);
    fireEvent.click(screen.getByRole("button", { name: /Use my location/ }));
    expect(await screen.findByText(text.denied)).toBeTruthy();
  });

  it("a city works without sharing any location", async () => {
    const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({ places: [] })));
    vi.stubGlobal("fetch", fetch);
    vi.stubGlobal("navigator", {});
    render(<NearMe text={text} lang="en" />);
    fireEvent.click(screen.getByRole("button", { name: "Or look around Mumbai" }));
    expect(await screen.findByText(text.none)).toBeTruthy();
    expect(fetch.mock.calls[0][0]).toContain("r=25000");
  });

  it("shows when the service is down", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}", { status: 503 })));
    render(<NearMe text={text} lang="en" />);
    fireEvent.click(screen.getByRole("button", { name: "Or look around Mumbai" }));
    expect(await screen.findByText(text.unavailable)).toBeTruthy();
  });
});
