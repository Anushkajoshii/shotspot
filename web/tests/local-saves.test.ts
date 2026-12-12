import { afterEach, describe, expect, it, vi } from "vitest";

const upsert = vi.fn();
vi.mock("@/lib/auth/browser", () => ({
  supabaseBrowser: () => ({
    auth: { getUser: async () => ({ data: { user: { id: "u1" } } }) },
    from: () => ({ upsert }),
  }),
}));

import { mergeLocalSaves } from "@/lib/auth/mine";
import { readLocalSaves, saveLocally, setVisitedLocally } from "@/lib/localSaves";

afterEach(() => {
  window.localStorage.clear();
  upsert.mockReset();
});

describe("bucket list in the browser", () => {
  it("drops anything malformed someone put in storage", () => {
    window.localStorage.setItem("shotspot.saves.v1", JSON.stringify([{ place_id: -1 }, "x", { place_id: 5, name: "A".repeat(999) }]));
    const saves = readLocalSaves();
    expect(saves).toHaveLength(1);
    expect(saves[0].name).toHaveLength(200);
    window.localStorage.setItem("shotspot.saves.v1", "{not json");
    expect(readLocalSaves()).toEqual([]);
  });

  it("moves into the account on sign-in, keeping visited, then clears", async () => {
    upsert.mockResolvedValue({ error: null });
    saveLocally({ id: 3, name: "Gateway of India", city: "Mumbai" });
    setVisitedLocally(3, true);
    expect(await mergeLocalSaves()).toBe(1);
    expect(upsert).toHaveBeenCalledWith([{ user_id: "u1", place_id: 3, visited: true }], { onConflict: "user_id,place_id" });
    expect(readLocalSaves()).toEqual([]);
  });

  it("stores the rest one by one when a saved place has since gone", async () => {
    upsert.mockResolvedValueOnce({ error: { message: "foreign key" } }).mockResolvedValue({ error: null });
    saveLocally({ id: 3, name: "A", city: "Mumbai" });
    saveLocally({ id: 4, name: "B", city: "Mumbai" });
    await mergeLocalSaves();
    expect(upsert).toHaveBeenCalledTimes(3);
    expect(readLocalSaves()).toEqual([]);
  });

  it("does nothing when there's nothing saved", async () => {
    expect(await mergeLocalSaves()).toBe(0);
    expect(upsert).not.toHaveBeenCalled();
  });
});
