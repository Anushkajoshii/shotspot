/**
 * Links that open turn-by-turn directions to a spot in the visitor's own
 * maps app. They're plain links: nothing loads from Google or Apple until
 * the visitor taps one.
 */
const fixed = (n: number) => n.toFixed(6);

export function googleDirections(lat: number, lon: number): string {
  return `https://www.google.com/maps/dir/?api=1&destination=${fixed(lat)},${fixed(lon)}`;
}

export function appleDirections(lat: number, lon: number, name?: string): string {
  const q = name ? `&q=${encodeURIComponent(name)}` : "";
  return `https://maps.apple.com/?daddr=${fixed(lat)},${fixed(lon)}${q}`;
}
