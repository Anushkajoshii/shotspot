import { describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen } from "@testing-library/react";
import en from "@/i18n/dictionaries/en.json";
import { ALL_ROUNDS, gameNumber, indiaDate, metres, points, roundsFor, shareText } from "@/lib/guessr";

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
    expect(points(1386)).toBeGreaterThan(495);
    expect(points(1386)).toBeLessThan(505);
    expect(points(20_000)).toBe(0);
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
    const { unmount } = render(<GuessGame date="2026-12-12" rounds={rounds} dict={en} shareUrl="https://x/en/guess" />);
    for (let i = 0; i < 5; i++) {
      expect(screen.getByRole("button", { name: en.guess.guess }).hasAttribute("disabled")).toBe(true);
      fireEvent.click(screen.getByRole("button", { name: "tap map" }));
      fireEvent.click(screen.getByRole("button", { name: en.guess.guess }));
      expect(screen.getByText(/1\.0 km away/)).toBeTruthy();
      expect(screen.getByText(`It was ${rounds[i].name}`)).toBeTruthy();
      fireEvent.click(screen.getByRole("button", { name: /Next round|See your score/ }));
    }
    expect(screen.getByText(/of 5,000/)).toBeTruthy();
    unmount();
    // Back later the same day: the score, not a new game.
    await act(async () => {
      render(<GuessGame date="2026-12-12" rounds={rounds} dict={en} shareUrl="https://x/en/guess" />);
    });
    expect(screen.getByRole("button", { name: en.guess.share })).toBeTruthy();
  });
});
