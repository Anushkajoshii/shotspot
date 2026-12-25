import { describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen } from "@testing-library/react";
import en from "@/i18n/dictionaries/en.json";
import {
  ALL_ROUNDS, gameNumber, indiaDate, metres, points, roundsFor, shareText,
  filmDeck, hintCentre, HINT_RADIUS_M, livesLeft, nearest, photoDeck, rank, verdict, type Clue, type Spot,
} from "@/lib/guessr";

const at = (name: string, lat: number, lon = 72.8): Spot => ({ id: 1, name, lat, lon, films: [] });
const films: Clue[] = [
  { key: "film-1", spots: [at("Far", 19.3), at("Near", 18.909)], film: { title: "Two Spots", year: 2001, poster: null } },
];

vi.mock("next/dynamic", () => ({
  // The real map needs WebGL; a button that "taps" 1 km north of the answer stands in.
  default: () =>
    function FakeMap({ onPick, truth }: { onPick: (p: { lat: number; lon: number }) => void; truth: unknown }) {
      return (
        <button type="button" disabled={!!truth} onClick={() => onPick({ lat: 18.9, lon: 72.8 })}>
          tap map
        </button>
      );
    },
}));

const days = (n: number) => Array.from({ length: n }, (_, i) => new Date(Date.UTC(2026, 11, 12 + i)).toISOString().slice(0, 10));

describe("daily rounds", () => {
  it("every round has a credited, freely licensed Commons photo", () => {
    expect(ALL_ROUNDS.length).toBeGreaterThan(100);
    for (const r of ALL_ROUNDS) {
      expect(r.photo).toMatch(/^https:\/\/(upload|thumb)\.wikimedia\.org\//);
      expect(r.author.length).toBeGreaterThan(0);
      expect(r.licence).not.toMatch(/\bNC\b|\bND\b/);
    }
  });

  it("gives five rounds a day, the same for everyone, easiest first", () => {
    const a = roundsFor("2026-12-20");
    expect(a).toHaveLength(5);
    expect(roundsFor("2026-12-20").map((r) => r.key)).toEqual(a.map((r) => r.key));
    const order = { easy: 0, medium: 1, hard: 2 };
    expect(a.map((r) => order[r.level])).toEqual([...a.map((r) => order[r.level])].sort());
  });

  it("repeats no spot in a whole pass through them (7 test days and far beyond)", () => {
    const pass = Math.floor(ALL_ROUNDS.length / 5);
    const keys = days(pass).flatMap((d) => roundsFor(d).map((r) => r.key));
    expect(new Set(keys).size).toBe(keys.length);
    expect(pass).toBeGreaterThanOrEqual(7);
  });

  it("starts a new day at midnight in India, not in London", () => {
    expect(indiaDate(Date.UTC(2026, 11, 12, 18, 29))).toBe("2026-12-12");
    expect(indiaDate(Date.UTC(2026, 11, 12, 18, 31))).toBe("2026-12-13");
    expect(gameNumber("2026-12-12")).toBe(1);
    expect(gameNumber("2026-12-19")).toBe(8);
  });
});

describe("scoring", () => {
  it("gives full points on the spot and fewer the further away", () => {
    expect(points(10)).toBe(1000);
    expect([points(1000), points(3000), points(10_000)]).toEqual([779, 472, 82]);
    expect(points(60_000)).toBe(0);
    expect(points(10, true)).toBe(750); // a hint costs 250
    expect(points(9000, true)).toBe(0); // and never takes a score below zero
    expect(points(Number.NaN)).toBe(0);
    expect(Math.round(metres({ lat: 18.9, lon: 72.8 }, { lat: 18.909, lon: 72.8 }))).toBe(1001);
  });

  it("shares a score grid with the game number and no spot names", () => {
    const text = shareText("2026-12-13", [1000, 500, 200, 50, 900], "https://x/en/guess");
    expect(text).toBe("ShotGuessr #2 · 2,650/5000\n🟩🟨🟧🟥🟩\nhttps://x/en/guess");
  });
});

describe("the game", () => {
  it("plays five rounds and remembers today's score", async () => {
    localStorage.clear();
    const { GuessGame } = await import("@/components/GuessGame");
    const rounds = roundsFor("2026-12-12").map((r) => ({ ...r, lat: 18.909, lon: 72.8 }));
    const { unmount } = render(<GuessGame date="2026-12-12" rounds={rounds} dict={en} spots={[]} films={films} lang="en" shareUrl="https://x/en/guess" />);
    for (let i = 0; i < 5; i++) {
      expect(screen.getByRole("button", { name: en.guess.guess }).hasAttribute("disabled")).toBe(true);
      fireEvent.click(screen.getByRole("button", { name: "tap map" }));
      fireEvent.click(screen.getByRole("button", { name: en.guess.guess }));
      expect(screen.getByText(/· 1 km away/)).toBeTruthy();
      expect(screen.getByText(`It was ${rounds[i].name}`)).toBeTruthy();
      fireEvent.click(screen.getByRole("button", { name: /Next round|See your score/ }));
    }
    expect(screen.getByRole("heading", { name: "3,895 / 5,000" })).toBeTruthy();
    unmount();
    // Back later the same day: the score, not a new game.
    await act(async () => {
      render(<GuessGame date="2026-12-12" rounds={rounds} dict={en} spots={[]} films={films} lang="en" shareUrl="https://x/en/guess" />);
    });
    expect(screen.getByRole("button", { name: en.guess.share })).toBeTruthy();
  });

  it("endless can be played again and again, and three bad rounds end it", async () => {
    localStorage.clear();
    const { GuessGame } = await import("@/components/GuessGame");
    render(<GuessGame date="2026-12-12" rounds={roundsFor("2026-12-12")} dict={en} spots={[]} films={films} lang="en" shareUrl="https://x" />);
    for (let game = 0; game < 2; game++) {
      fireEvent.click(screen.getByRole("button", { name: game === 0 ? "Endless" : en.guess.again }));
      let rounds = 0;
      while (!screen.queryByText("Game over")) {
        expect(++rounds).toBeLessThan(140);
        fireEvent.click(screen.getByRole("button", { name: "tap map" }));
        fireEvent.click(screen.getByRole("button", { name: en.guess.guess }));
        fireEvent.click(screen.getByRole("button", { name: /Next round|See your score/ }));
      }
      expect(rounds).toBeGreaterThanOrEqual(3);
      expect(screen.getByRole("heading", { level: 1 }).textContent).toMatch(new RegExp(`/ ${(rounds * 1000).toLocaleString("en-IN")}$`));
    }
  });

  it("a film shot at two places takes the nearer one, and a hint costs points", async () => {
    localStorage.clear();
    const { GuessGame } = await import("@/components/GuessGame");
    render(<GuessGame date="2026-12-12" rounds={roundsFor("2026-12-12")} dict={en} spots={[]} films={films} lang="en" shareUrl="https://x" />);
    fireEvent.click(screen.getByRole("button", { name: "Film clues" }));
    expect(screen.getByText("Two Spots")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Hint/ }));
    fireEvent.click(screen.getByRole("button", { name: "tap map" }));
    fireEvent.click(screen.getByRole("button", { name: en.guess.guess }));
    expect(screen.getByText("It was shot at Near")).toBeTruthy();
    expect(screen.getAllByText("529")).toHaveLength(2); // the round and the running total: // 779 for 1 km, less 250
  });
});

describe("endless rules", () => {
  it("deals every photo once, and asks no film spot twice", () => {
    const deck = photoDeck(new Map());
    expect(new Set(deck.map((c) => c.key)).size).toBe(ALL_ROUNDS.length);
    const same = [1, 2, 3].map((n) => ({ ...films[0], key: `film-${n}`, spots: [at("Film City", 19.16)] }));
    expect(filmDeck([...same, ...films])).toHaveLength(2);
  });

  it("a round under 400 costs one of three lives", () => {
    expect([livesLeft([]), livesLeft([399, 400]), livesLeft([0, 1, 2]), livesLeft([0, 0, 0, 0])]).toEqual([3, 2, 0, 0]);
  });

  it("the hint circle always holds the spot, never at its centre", () => {
    for (const c of photoDeck(new Map())) {
      const off = metres(hintCentre(c), c.spots[0]);
      expect(off).toBeLessThan(HINT_RADIUS_M);
      expect(off).toBeGreaterThan(HINT_RADIUS_M / 5);
    }
  });

  it("names the result", () => {
    expect([50, 800, 3000, 9000, 30_000].map(verdict)).toEqual(["spot", "close", "near", "far", "lost"]);
    expect([rank(4500, 5000), rank(3500, 5000), rank(2200, 5000), rank(0, 0)]).toEqual(["director", "scout", "local", "tourist"]);
    expect(nearest({ lat: 18.9, lon: 72.8 }, films[0]).spot.name).toBe("Near");
  });
});
