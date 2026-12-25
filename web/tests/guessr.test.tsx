import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import en from "@/i18n/dictionaries/en.json";
import {
  ALL_ROUNDS, metres, points, shareText, surpriseDeck,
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

describe("photo rounds", () => {
  it("every round has a credited, freely licensed Commons photo", () => {
    expect(ALL_ROUNDS.length).toBeGreaterThan(100);
    for (const r of ALL_ROUNDS) {
      expect(r.photo).toMatch(/^https:\/\/(upload|thumb)\.wikimedia\.org\//);
      expect(r.author.length).toBeGreaterThan(0);
      expect(r.licence).not.toMatch(/\bNC\b|\bND\b/);
    }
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

  it("shares a score grid with the mode, the most possible and no spot names", () => {
    const text = shareText("Movies", [1000, 500, 200, 50, 900], "https://x/en/guess");
    expect(text).toBe("ShotGuessr: Movies · 2,650/5,000\n🟩🟨🟧🟥🟩\nhttps://x/en/guess");
  });
});

describe("the game", () => {
  async function game(clues = films) {
    localStorage.clear();
    const { GuessGame } = await import("@/components/GuessGame");
    render(<GuessGame dict={en} spots={[]} films={clues} lang="en" shareUrl="https://x" />);
  }

  it("opens with three things to play, and no daily game", async () => {
    await game();
    for (const name of [/^Play for places/, /^Play for movies/, /^Surprise me/]) expect(screen.getByRole("button", { name })).toBeTruthy();
    expect(JSON.stringify(en.guess)).not.toMatch(/daily|endless|today|tomorrow/i);
  });

  it("without the database, movies are off and places still play", async () => {
    await game([]);
    expect(screen.getByRole("button", { name: /^Play for movies/ }).hasAttribute("disabled")).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: /^Surprise me/ }));
    expect(screen.getByRole("img", { name: "A Mumbai filming spot, round 1" })).toBeTruthy();
  });

  it("can be played again and again, and three bad rounds end it", async () => {
    await game();
    for (let turn = 0; turn < 2; turn++) {
      fireEvent.click(screen.getByRole("button", { name: turn === 0 ? /^Play for places/ : en.guess.again }));
      let rounds = 0;
      while (!screen.queryByText(/Game over|whole deck/)) {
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
    await game();
    fireEvent.click(screen.getByRole("button", { name: /^Play for movies/ }));
    expect(screen.getByText("Two Spots")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Hint/ }));
    fireEvent.click(screen.getByRole("button", { name: "tap map" }));
    fireEvent.click(screen.getByRole("button", { name: en.guess.guess }));
    expect(screen.getByText("It was shot at Near")).toBeTruthy();
    expect(screen.getAllByText("529")).toHaveLength(2); // the round and the running total: // 779 for 1 km, less 250
  });
});

describe("decks and lives", () => {
  it("deals every photo once, and asks no film spot twice", () => {
    const deck = photoDeck(new Map());
    expect(new Set(deck.map((c) => c.key)).size).toBe(ALL_ROUNDS.length);
    const same = [1, 2, 3].map((n) => ({ ...films[0], key: `film-${n}`, spots: [at("Film City", 19.16)] }));
    expect(filmDeck([...same, ...films])).toHaveLength(2);
  });

  it("a surprise mixes places and movies from the start, with no spot twice", () => {
    const movies = Array.from({ length: 30 }, (_, n) => ({ ...films[0], key: `film-${n}`, spots: [at(n ? `Spot ${n}` : ALL_ROUNDS[0].name, 19)] }));
    const deck = surpriseDeck(new Map(), movies);
    expect(deck.slice(0, 10).filter((c) => c.film)).toHaveLength(5);
    const names = deck.flatMap((c) => c.spots.map((s) => s.name));
    expect(names.filter((n) => n === ALL_ROUNDS[0].name)).toHaveLength(1);
    expect(surpriseDeck(new Map(), [])).toHaveLength(ALL_ROUNDS.length);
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
