import { describe, expect, it } from "vitest";
import { bearing, distance, headingFrom, needsCalibration, normalise, relative, screenX, smoothHeading } from "@/lib/compass";

const GATEWAY = { lat: 18.922, lon: 72.8347 };
const TAJ = { lat: 18.9217, lon: 72.8332 }; // just west of the Gateway

describe("directions", () => {
  it("normalises and compares angles across north", () => {
    expect(normalise(-10)).toBe(350);
    expect(normalise(370)).toBe(10);
    expect(relative(10, 350)).toBe(20); // 20° to the right, through north
    expect(relative(350, 10)).toBe(-20);
    expect(relative(180, 0)).toBe(180);
  });

  it("knows the cardinal bearings", () => {
    const o = { lat: 0, lon: 0 };
    expect(bearing(o, { lat: 1, lon: 0 })).toBeCloseTo(0, 5);
    expect(bearing(o, { lat: 0, lon: 1 })).toBeCloseTo(90, 5);
    expect(bearing(o, { lat: -1, lon: 0 })).toBeCloseTo(180, 5);
    expect(bearing(o, { lat: 0, lon: -1 })).toBeCloseTo(270, 5);
    expect(bearing(GATEWAY, TAJ)).toBeGreaterThan(250); // west-ish
  });

  it("measures distance", () => {
    expect(distance(GATEWAY, TAJ)).toBeGreaterThan(150);
    expect(distance(GATEWAY, TAJ)).toBeLessThan(180);
    expect(distance({ lat: 0, lon: 0 }, { lat: 1, lon: 0 })).toBeCloseTo(111_195, -2);
  });
});

describe("smoothing", () => {
  it("averages through north instead of swinging to south", () => {
    const h = smoothHeading(359, 1, 0.5);
    expect(Math.min(h, 360 - h)).toBeLessThan(0.01);
  });

  it("follows a turn gradually and settles", () => {
    let h: number | null = null;
    h = smoothHeading(h, 90);
    expect(h).toBe(90);
    h = smoothHeading(h, 120, 0.15);
    expect(h).toBeGreaterThan(90);
    expect(h).toBeLessThan(100);
    for (let i = 0; i < 60; i++) h = smoothHeading(h, 120, 0.15);
    expect(h).toBeCloseTo(120, 1);
  });

  it("damps jitter", () => {
    let h: number | null = 45;
    const noisy = [50, 40, 52, 38, 49, 41];
    for (const r of noisy) h = smoothHeading(h, r, 0.15);
    expect(Math.abs((h as number) - 45)).toBeLessThan(3);
  });
});

describe("reading the compass", () => {
  it("uses iOS's compass heading, adjusted for screen rotation", () => {
    expect(headingFrom({ alpha: 10, webkitCompassHeading: 75 })).toBe(75);
    expect(headingFrom({ alpha: 10, webkitCompassHeading: 300 }, 90)).toBe(30);
  });

  it("turns Android's absolute alpha into a clockwise heading", () => {
    expect(headingFrom({ alpha: 90, absolute: true })).toBe(270);
    expect(headingFrom({ alpha: 0, absolute: true })).toBe(0);
  });

  it("refuses readings that aren't tied to north", () => {
    expect(headingFrom({ alpha: 90, absolute: false })).toBeNull();
    expect(headingFrom({ alpha: null, absolute: true })).toBeNull();
    expect(headingFrom({ alpha: 90, webkitCompassHeading: -1 })).toBeNull();
  });

  it("asks for a figure-8 when iOS says the compass is off", () => {
    expect(needsCalibration({ alpha: 0, webkitCompassAccuracy: 40 })).toBe(true);
    expect(needsCalibration({ alpha: 0, webkitCompassAccuracy: -1 })).toBe(true);
    expect(needsCalibration({ alpha: 0, webkitCompassAccuracy: 10 })).toBe(false);
    expect(needsCalibration({ alpha: 0, absolute: true })).toBe(false);
  });
});

describe("placing labels", () => {
  it("puts targets across the screen inside the field of view", () => {
    expect(screenX(90, 90)).toBe(0.5); // straight ahead: centre
    expect(screenX(120, 90)).toBe(1); // edge of a 60° view
    expect(screenX(75, 90)).toBe(0.25);
    expect(screenX(5, 355)).toBeCloseTo(0.6667, 3); // across north
    expect(screenX(200, 90)).toBeNull(); // behind you
  });
});
