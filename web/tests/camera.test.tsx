import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { CameraView } from "@/components/CameraView";
import en from "@/i18n/dictionaries/en.json";

const ME = { latitude: 18.922, longitude: 72.8347 };
// East of me (bearing ~90°), west of me (~270°), and a city-level place.
const PLACES = [
  { place_id: 1, name: "East Spot", city: "Mumbai", country: "India", lat: 18.922, lon: 72.845,
    precision: "spot", distance_m: 1100, popularity: 5, productions: [{ id: 9, title: "Film East", type: "film", year: 2020, poster_url: null }] },
  { place_id: 2, name: "West Spot", city: "Mumbai", country: "India", lat: 18.922, lon: 72.825,
    precision: "spot", distance_m: 1000, popularity: 5, productions: [] },
  { place_id: 3, name: "Mumbai", city: "Mumbai", country: "India", lat: 18.93, lon: 72.835,
    precision: "city", distance_m: 900, popularity: 50, productions: [] },
];

let stopTrack: ReturnType<typeof vi.fn>;

function setup({ camera = true, places = PLACES } = {}) {
  stopTrack = vi.fn();
  const getUserMedia = camera
    ? vi.fn().mockResolvedValue({ getTracks: () => [{ stop: stopTrack }] })
    : vi.fn().mockRejectedValue(new Error("NotAllowedError"));
  vi.stubGlobal("navigator", {
    mediaDevices: { getUserMedia },
    geolocation: { getCurrentPosition: (ok: PositionCallback) => ok({ coords: ME } as GeolocationPosition) },
  });
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ places }))));
  return { getUserMedia };
}

function turnTo(reading: Record<string, unknown>) {
  act(() => {
    const e = new Event("deviceorientationabsolute");
    Object.assign(e, reading);
    window.dispatchEvent(e);
  });
}

beforeEach(() => {
  vi.stubGlobal("requestAnimationFrame", (cb: FrameRequestCallback) => setTimeout(() => cb(0), 0) as unknown as number);
  vi.stubGlobal("cancelAnimationFrame", (id: number) => clearTimeout(id));
  Object.defineProperty(HTMLMediaElement.prototype, "play", { configurable: true, value: () => Promise.resolve() });
  Object.defineProperty(HTMLMediaElement.prototype, "srcObject", { configurable: true, writable: true, value: null });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("camera view", () => {
  it("shows the exact spot you face, not the one behind you or city-level places", async () => {
    const { getUserMedia } = setup();
    render(<CameraView text={en.camera} lang="en" />);
    fireEvent.click(screen.getByRole("button", { name: /Start camera/ }));
    expect(await screen.findByRole("button", { name: en.camera.stop })).toBeTruthy();
    expect(getUserMedia).toHaveBeenCalledWith({ video: { facingMode: { ideal: "environment" } }, audio: false });
    // A real compass sends readings continuously; keep sending until the page
    // is listening and the places have arrived (slower machines take longer).
    const label = await vi.waitFor(
      () => {
        turnTo({ alpha: 270, absolute: true }); // facing east
        return screen.getByRole("link", { name: /East Spot/ });
      },
      { timeout: 5000, interval: 50 },
    );
    expect(label.getAttribute("href")).toBe("/en/place/1-east-spot");
    expect(label.getAttribute("style")).toMatch(/left: 50%/); // straight ahead: centre
    expect(screen.queryByRole("link", { name: /West Spot/ })).toBeNull();
    expect(screen.queryByRole("link", { name: /^Mumbai/ })).toBeNull();
    expect(screen.getByText(/Facing E 90°/)).toBeTruthy();
  });

  it("stopping releases the camera", async () => {
    setup();
    render(<CameraView text={en.camera} lang="en" />);
    fireEvent.click(screen.getByRole("button", { name: /Start camera/ }));
    fireEvent.click(await screen.findByRole("button", { name: en.camera.stop }));
    expect(stopTrack).toHaveBeenCalled();
    expect(screen.getByRole("button", { name: /Start camera/ })).toBeTruthy();
  });

  it("asks for a figure-8 when the compass is unsure", async () => {
    setup();
    render(<CameraView text={en.camera} lang="en" />);
    fireEvent.click(screen.getByRole("button", { name: /Start camera/ }));
    await screen.findByRole("button", { name: en.camera.stop });
    await vi.waitFor(
      () => {
        turnTo({ alpha: 0, webkitCompassHeading: 90, webkitCompassAccuracy: 50 });
        return screen.getByText(en.camera.calibrate);
      },
      { timeout: 5000, interval: 50 },
    );
  });

  it("explains a missing compass", async () => {
    setup();
    render(<CameraView text={en.camera} lang="en" />);
    fireEvent.click(screen.getByRole("button", { name: /Start camera/ }));
    expect(await screen.findByText(en.camera.noCompass, {}, { timeout: 4000 })).toBeTruthy();
  });

  it("a refused camera points to the list instead", async () => {
    setup({ camera: false });
    render(<CameraView text={en.camera} lang="en" />);
    fireEvent.click(screen.getByRole("button", { name: /Start camera/ }));
    expect((await screen.findByRole("alert")).textContent).toContain(en.camera.noCamera);
    expect(screen.getByRole("link", { name: /Near me list/ }).getAttribute("href")).toBe("/en/near");
  });

  it("says when no exact spots are near", async () => {
    setup({ places: [PLACES[2]] });
    render(<CameraView text={en.camera} lang="en" />);
    fireEvent.click(screen.getByRole("button", { name: /Start camera/ }));
    expect(await screen.findByText(en.camera.none)).toBeTruthy();
  });
});
