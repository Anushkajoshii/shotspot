import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import en from "@/i18n/dictionaries/en.json";
import { contentSecurityPolicy } from "@/proxy";
import type { FeedItem } from "@/lib/feed";

let currentUser: unknown = null;
vi.mock("@/lib/auth/useUser", () => ({ useUser: () => currentUser }));
vi.mock("next/navigation", () => ({ usePathname: () => "/en/place/3-gateway", useRouter: () => ({ push: vi.fn() }) }));
const mine = vi.hoisted(() => ({
  isSaved: vi.fn(),
  save: vi.fn(),
  unsave: vi.fn(),
  followId: vi.fn(),
  follow: vi.fn(),
  unfollow: vi.fn(),
  listSaves: vi.fn(),
  listFollows: vi.fn(),
  setVisited: vi.fn(),
  removeAll: vi.fn(),
  mergeLocalSaves: vi.fn(),
}));
vi.mock("@/lib/auth/mine", () => mine);
vi.mock("@/lib/auth/browser", () => ({
  supabaseBrowser: () => ({ rpc: vi.fn().mockResolvedValue({ data: [] }), auth: { signOut: vi.fn() } }),
  authConfigured: () => true,
}));

import { FollowButton, SaveButton } from "@/components/MineButtons";
import { MyShotSpot, forYou } from "@/components/MyShotSpot";
import { PlayTheScene } from "@/components/PlayTheScene";

const gateway = { id: 3, name: "Gateway of India", city: "Mumbai" };

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  window.localStorage.clear();
  currentUser = null;
});

describe("save and follow", () => {
  it("signed out: saves to this browser only, no sign-in asked", async () => {
    render(<SaveButton place={gateway} text={en.mine} />);
    expect(screen.queryByRole("link")).toBeNull();
    fireEvent.click(await screen.findByRole("button", { name: /☆ Save/ }));
    expect(await screen.findByRole("button", { name: /★ Saved/ })).toBeTruthy();
    expect(JSON.parse(window.localStorage.getItem("shotspot.saves.v1")!)).toEqual([
      expect.objectContaining({ place_id: 3, name: "Gateway of India", city: "Mumbai", visited: false }),
    ]);
    expect(mine.save).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: /★ Saved/ }));
    expect(await screen.findByRole("button", { name: /☆ Save/ })).toBeTruthy();
    expect(window.localStorage.getItem("shotspot.saves.v1")).toBeNull();
  });

  it("signing in moves this browser's saves into the account first", async () => {
    currentUser = { id: "u1" };
    mine.mergeLocalSaves.mockResolvedValue(1);
    mine.isSaved.mockResolvedValue(true);
    render(<SaveButton place={gateway} text={en.mine} />);
    expect(await screen.findByRole("button", { name: /★ Saved/ })).toBeTruthy();
    expect(mine.mergeLocalSaves).toHaveBeenCalled();
  });

  it("signed in: saving and un-saving a place", async () => {
    currentUser = { id: "u1" };
    mine.mergeLocalSaves.mockResolvedValue(0);
    mine.isSaved.mockResolvedValue(false);
    mine.save.mockResolvedValue(undefined);
    mine.unsave.mockResolvedValue(undefined);
    render(<SaveButton place={gateway} text={en.mine} />);
    const button = await screen.findByRole("button", { name: /☆ Save/ });
    await vi.waitFor(() => expect((button as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(button);
    expect(await screen.findByRole("button", { name: /★ Saved/ })).toBeTruthy();
    expect(mine.save).toHaveBeenCalledWith(3);
    fireEvent.click(screen.getByRole("button", { name: /★ Saved/ }));
    expect(await screen.findByRole("button", { name: /☆ Save/ })).toBeTruthy();
    expect(mine.unsave).toHaveBeenCalledWith(3);
  });

  it("following a star, and a failure shown gently", async () => {
    currentUser = { id: "u1" };
    mine.followId.mockResolvedValueOnce(null).mockResolvedValueOnce(42);
    mine.follow.mockResolvedValue(undefined);
    render(<FollowButton target={{ person_id: 7 }} text={en.mine} lang="en" />);
    const button = await screen.findByRole("button", { name: /\+ Follow/ });
    await vi.waitFor(() => expect((button as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(button);
    expect(await screen.findByRole("button", { name: /✓ Following/ })).toBeTruthy();
    expect(mine.follow).toHaveBeenCalledWith({ person_id: 7 });
    mine.unfollow.mockRejectedValue(new Error("offline"));
    fireEvent.click(screen.getByRole("button", { name: /✓ Following/ }));
    expect(await screen.findByText(en.mine.failed)).toBeTruthy();
  });
});

describe("My ShotSpot", () => {
  it("signed out: shows this browser's bucket list and offers sign-in as an option", async () => {
    window.localStorage.setItem("shotspot.saves.v1", JSON.stringify([
      { place_id: 3, name: "Gateway of India", city: "Mumbai", visited: false, saved_at: "2026-12-12T00:00:00Z" },
      { place_id: "x", name: "<script>" },
    ]));
    render(<MyShotSpot text={en.me} lang="en" />);
    expect((await screen.findByRole("link", { name: "Gateway of India, Mumbai" })).getAttribute("href")).toBe("/en/place/3-gateway-of-india");
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
    expect(screen.getByRole("link", { name: en.me.signIn }).getAttribute("href")).toBe("/en/signin?next=/en/me");
    fireEvent.click(screen.getByRole("checkbox"));
    expect(JSON.parse(window.localStorage.getItem("shotspot.saves.v1")!)[0].visited).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: en.me.remove }));
    expect(await screen.findByText(en.me.bucketEmpty)).toBeTruthy();
  });

  it("lists the bucket list and follows", async () => {
    currentUser = { id: "u1", email: "me@example.com" };
    mine.mergeLocalSaves.mockResolvedValue(0);
    mine.listSaves.mockResolvedValue([{ place_id: 3, visited: true, created_at: "", places: { id: 3, name: "Gateway of India", city: "Mumbai" } }]);
    mine.listFollows.mockResolvedValue([{ id: 1, production_id: null, person_id: 7, city: null, productions: null, people: { id: 7, name: "Jon Favreau" } }]);
    render(<MyShotSpot text={en.me} lang="en" />);
    expect((await screen.findByRole("link", { name: "Gateway of India, Mumbai" })).getAttribute("href")).toBe("/en/place/3-gateway-of-india");
    expect((screen.getByRole("checkbox") as HTMLInputElement).checked).toBe(true);
    expect(screen.getByRole("link", { name: "Jon Favreau" }).getAttribute("href")).toBe("/en/star/7-jon-favreau");
    expect(screen.getByText("Signed in as me@example.com")).toBeTruthy();
  });

  it("'new for you' keeps only what touches a follow", () => {
    const item = (over: Partial<FeedItem>): FeedItem => ({
      item_kind: "shot", item_id: 1, title: "X", subtitle: "Somewhere, Seoul", production_type: "film",
      place_id: 1, production_id: 1, lat: null, lon: null, poster_url: null, added_at: "", source: null, source_url: null,
      ...over,
    });
    const follows = [
      { id: 1, production_id: 9, person_id: null, city: null, productions: null, people: null },
      { id: 2, production_id: null, person_id: null, city: "Mumbai", productions: null, people: null },
    ];
    const items = [item({ item_id: 1, production_id: 9 }), item({ item_id: 2, subtitle: "Juhu, Mumbai" }), item({ item_id: 3 })];
    expect(forYou(items, follows).map((i) => i.item_id)).toEqual([1, 2]);
  });
});

describe("play the scene", () => {
  it("loads nothing from YouTube's player until tapped, then plays without cookies", () => {
    render(<PlayTheScene youtubeId="dQw4w9WgXcQ" title="Film A" text={en.scene} />);
    expect(document.querySelector("iframe")).toBeNull();
    expect(document.querySelector("img")!.getAttribute("src")).toBe("https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg");
    fireEvent.click(screen.getByRole("button", { name: /Play the trailer/ }));
    const frame = document.querySelector("iframe")!;
    expect(frame.getAttribute("src")).toBe("https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?autoplay=1&rel=0");
    expect(frame.getAttribute("sandbox")).toContain("allow-scripts");
  });

  it("ignores anything that isn't a YouTube id", () => {
    const { container } = render(<PlayTheScene youtubeId={'x" onload="alert(1)'} title="Film A" text={en.scene} />);
    expect(container.innerHTML).toBe("");
  });

  it("the page may only embed YouTube's privacy-enhanced player", () => {
    const frameSrc = contentSecurityPolicy("n").split("; ").find((d) => d.startsWith("frame-src"));
    expect(frameSrc).toBe("frame-src https://www.youtube-nocookie.com");
  });
});
