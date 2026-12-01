import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { renderToString } from "react-dom/server";

// Stand-in for the real map so the test never loads the 1 MB map library.
vi.mock("next/dynamic", () => ({
  default: () =>
    function MapStandIn({ label }: { label: string }) {
      return <div data-testid="map">{label}</div>;
    },
}));

import { TrailMapLazy } from "@/components/TrailMapLazy";

const props = { label: "Map of Gateway of India", points: [{ id: 1, name: "Gateway of India", lat: 18.922, lon: 72.8347 }] };

afterEach(cleanup);

describe("lazy map", () => {
  it("on detail pages, loads the map only when asked", () => {
    render(<TrailMapLazy load="tap" showLabel="Show map" {...props} />);
    expect(screen.queryByTestId("map")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Show map/ }));
    expect(screen.getByTestId("map").textContent).toBe(props.label);
  });

  it("renders the same placeholder on the server and in the browser (no hydration mismatch)", () => {
    const server = renderToString(<TrailMapLazy {...props} />);
    const { container } = render(<TrailMapLazy {...props} />);
    expect(server).toContain('role="img"');
    expect(container.innerHTML).toBe(server);
  });
});
