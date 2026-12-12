import { describe, expect, it } from "vitest";
import { MAX_STOPS, STOP_MIN, planTrip, tripDirections, tripMinutes, walkMinutes, type TripPlace } from "@/lib/trips";

// A line of spots 500 m apart going north, and one far away.
const line: TripPlace[] = Array.from({ length: 9 }, (_, i) => ({
  id: i + 1, name: `S${i + 1}`, lat: 18.92 + i * 0.0045, lon: 72.83, films: i % 2, popularity: 10,
}));
const far: TripPlace = { id: 99, name: "Far", lat: 19.2, lon: 72.9, films: 50, popularity: 100 };

describe("day trips", () => {
  it("walks from the start through at most six spots, never back", () => {
    const route = planTrip([...line, far], 1, 4);
    expect(route[0].id).toBe(1);
    expect(route.length).toBe(MAX_STOPS);
    expect(new Set(route.map((r) => r.id)).size).toBe(route.length);
    expect(route.some((r) => r.id === 99)).toBe(false); // 30 km is not a walk
  });

  it("fits the hours you have", () => {
    for (const h of [1, 2, 3]) {
      const route = planTrip(line, 1, h);
      expect(tripMinutes(route)).toBeLessThanOrEqual(h * 60);
    }
    expect(planTrip(line, 1, 1).length).toBeLessThan(planTrip(line, 1, 3).length);
  });

  it("prefers a filmed spot over an unfilmed one at the same distance", () => {
    const spots: TripPlace[] = [
      { id: 1, name: "Start", lat: 18.92, lon: 72.83, films: 0, popularity: 0 },
      { id: 2, name: "Plain", lat: 18.9245, lon: 72.83, films: 0, popularity: 5 },
      { id: 3, name: "Filmed", lat: 18.9155, lon: 72.83, films: 3, popularity: 5 },
    ];
    expect(planTrip(spots, 1, 1)[1].name).toBe("Filmed");
  });

  it("returns nothing for an unknown start or no time", () => {
    expect(planTrip(line, 1234, 2)).toEqual([]);
    expect(planTrip(line, 1, 0)).toEqual([]);
  });

  it("times a walk on real streets and links the whole route", () => {
    expect(walkMinutes(1000)).toBe(17);
    expect(STOP_MIN).toBe(20);
    const url = tripDirections(planTrip(line, 1, 2))!;
    expect(url).toMatch(/^https:\/\/www\.google\.com\/maps\/dir\/\?api=1&travelmode=walking&origin=18\.920000,72\.830000/);
    expect(tripDirections(planTrip(line, 1, 0.1))).toBeNull();
  });
});
