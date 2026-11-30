/** Compass and direction maths for the camera view. Pure: no browser APIs. */

const toRad = (d: number) => (d * Math.PI) / 180;
const toDeg = (r: number) => (r * 180) / Math.PI;

/** 0..360 */
export function normalise(deg: number): number {
  return ((deg % 360) + 360) % 360;
}

/** -180..180: how far `target` is to the right (+) or left (-) of `heading`. */
export function relative(target: number, heading: number): number {
  const d = normalise(target - heading);
  return d > 180 ? d - 360 : d;
}

export interface Point {
  lat: number;
  lon: number;
}

/** Initial compass bearing from `a` to `b`, in degrees from north (0..360). */
export function bearing(a: Point, b: Point): number {
  const φ1 = toRad(a.lat);
  const φ2 = toRad(b.lat);
  const Δλ = toRad(b.lon - a.lon);
  const y = Math.sin(Δλ) * Math.cos(φ2);
  const x = Math.cos(φ1) * Math.sin(φ2) - Math.sin(φ1) * Math.cos(φ2) * Math.cos(Δλ);
  return normalise(toDeg(Math.atan2(y, x)));
}

/** Great-circle distance in metres. */
export function distance(a: Point, b: Point): number {
  const R = 6_371_000;
  const dφ = toRad(b.lat - a.lat);
  const dλ = toRad(b.lon - a.lon);
  const h = Math.sin(dφ / 2) ** 2 + Math.cos(toRad(a.lat)) * Math.cos(toRad(b.lat)) * Math.sin(dλ / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
}

/**
 * Smooth a jittery compass. A plain average breaks at north (the average of
 * 359° and 1° must be 0°, not 180°), so headings are averaged as unit vectors.
 * `amount` is how much of the new reading to take (0..1); `null` starts fresh.
 */
export function smoothHeading(previous: number | null, reading: number, amount = 0.15): number {
  if (previous === null) return normalise(reading);
  const x = (1 - amount) * Math.cos(toRad(previous)) + amount * Math.cos(toRad(reading));
  const y = (1 - amount) * Math.sin(toRad(previous)) + amount * Math.sin(toRad(reading));
  return normalise(toDeg(Math.atan2(y, x)));
}

/** What a deviceorientation event carries (iOS adds the webkit fields). */
export interface OrientationReading {
  alpha: number | null;
  absolute?: boolean;
  webkitCompassHeading?: number;
  webkitCompassAccuracy?: number;
}

/**
 * Which way the back camera points, in degrees from north, or null when the
 * reading isn't tied to north (then the camera view can't place anything).
 * `screenAngle` is the screen's rotation (0 portrait, 90 landscape).
 */
export function headingFrom(e: OrientationReading, screenAngle = 0): number | null {
  if (typeof e.webkitCompassHeading === "number" && e.webkitCompassHeading >= 0) {
    return normalise(e.webkitCompassHeading + screenAngle); // iOS: already clockwise from north
  }
  if (e.absolute && typeof e.alpha === "number") {
    return normalise(360 - e.alpha + screenAngle); // Android: alpha is counter-clockwise
  }
  return null;
}

/** iOS reports accuracy in degrees; worse than 25° means the compass needs a figure-8. */
export function needsCalibration(e: OrientationReading): boolean {
  return typeof e.webkitCompassAccuracy === "number" && (e.webkitCompassAccuracy < 0 || e.webkitCompassAccuracy > 25);
}

/**
 * Where a target appears across the screen: 0 = left edge, 1 = right edge, or
 * null when it's outside the camera's field of view (about 60° on phones).
 */
export function screenX(targetBearing: number, heading: number, fieldOfView = 60): number | null {
  const rel = relative(targetBearing, heading);
  const half = fieldOfView / 2;
  if (Math.abs(rel) > half) return null;
  return 0.5 + rel / fieldOfView;
}
