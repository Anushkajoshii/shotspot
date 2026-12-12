import { describe, expect, it } from "vitest";
import { NO_FILTER, passes, usable } from "@/lib/placeFilters";
import type { ProductionRef } from "@/lib/explore";

const film = (year: number | null, type: ProductionRef["type"] = "film"): ProductionRef => ({ id: 1, title: "t", type, year, poster_url: null });
const gateway = { productions: [film(2001), film(2019, "series")], tone: "known" as const };
const empty = { productions: [], tone: "few" as const };

describe("city filters", () => {
  it("keeps a spot when one title matches kind and decade together", () => {
    expect(passes(gateway, NO_FILTER)).toBe(true);
    expect(passes(gateway, { ...NO_FILTER, kind: "series", decade: "2010" })).toBe(true);
    expect(passes(gateway, { ...NO_FILTER, kind: "series", decade: "2000" })).toBe(false);
    expect(passes(gateway, { ...NO_FILTER, decade: "older" })).toBe(false);
    expect(passes({ productions: [film(1975)], tone: null }, { ...NO_FILTER, decade: "older" })).toBe(true);
  });

  it("filters by how well photo search knows the spot", () => {
    expect(passes(gateway, { ...NO_FILTER, tone: "known" })).toBe(true);
    expect(passes(empty, { ...NO_FILTER, tone: "known" })).toBe(false);
    expect(passes(empty, NO_FILTER)).toBe(true);
    expect(passes(empty, { ...NO_FILTER, kind: "film" })).toBe(false);
  });

  it("offers only choices that leave something on the map", () => {
    const u = usable([gateway, empty]);
    expect(u.kinds).toEqual(["all", "film", "series"]);
    expect(u.decades).toEqual(["all", "2010", "2000"]);
    expect(u.tones).toEqual(["all", "known", "few"]);
  });
});
