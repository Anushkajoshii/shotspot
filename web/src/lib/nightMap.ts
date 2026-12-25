import type { StyleSpecification } from "maplibre-gl";

/** The night map: OpenFreeMap's dark style in ShotSpot's own colours. */
const STYLE = "https://tiles.openfreemap.org/styles/dark";
export const WORKER_URL = "/vendor/maplibre-gl-worker.mjs";
export const MUMBAI: [number, number] = [72.88, 19.08];

const COLOURS: [RegExp, string, string][] = [
  // layer id, paint property, colour
  [/^background$/, "background-color", "#26211b"],
  [/^water$/, "fill-color", "#0c1b27"],
  [/^waterway$/, "line-color", "#0c1b27"],
  [/^landcover_wood$|^landuse_park$/, "fill-color", "#26301f"],
  [/^landuse_residential$/, "fill-color", "#2b251e"],
  [/^building$/, "fill-color", "#342d24"],
  [/^highway_(path|minor)$/, "line-color", "#3b332a"],
  [/^highway_major_(inner|subtle)$/, "line-color", "#54483a"],
  [/^highway_motorway_(inner|subtle)$/, "line-color", "#7a6549"],
  [/^railway(_minor|_transit)?$/, "line-color", "#4a4a4e"],
  [/^place_|^highway_name/, "text-color", "#cfc4b4"],
  [/^place_|^highway_name/, "text-halo-color", "#17130e"],
];

/** Repaints the style. Pure, so a change in the style can't break the map. */
export function repaint(style: StyleSpecification): StyleSpecification {
  return {
    ...style,
    layers: style.layers.map((l) => {
      const paint: Record<string, unknown> = { ...(l.paint ?? {}) };
      delete paint["fill-pattern"]; // drawn over the colour, and its image is missing
      for (const [id, prop, colour] of COLOURS) if (id.test(l.id)) paint[prop] = colour;
      return { ...l, paint } as typeof l;
    }),
  };
}

/** The repainted style, or the plain dark one if it can't be read. */
export async function nightStyle(): Promise<StyleSpecification | string> {
  try {
    const res = await fetch(STYLE, { signal: AbortSignal.timeout(8000) });
    if (!res.ok) return STYLE;
    return repaint((await res.json()) as StyleSpecification);
  } catch {
    return STYLE;
  }
}
