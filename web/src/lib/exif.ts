/**
 * Read GPS coordinates from a photo, on the device only.
 * Used only when the person ticks "use the photo's location".
 */
export async function readPhotoLocation(file: Blob): Promise<{ lat: number; lon: number } | null> {
  try {
    const exifr = await import("exifr");
    const gps = await exifr.gps(file);
    if (!gps || !Number.isFinite(gps.latitude) || !Number.isFinite(gps.longitude)) return null;
    if (Math.abs(gps.latitude) > 90 || Math.abs(gps.longitude) > 180) return null;
    return { lat: gps.latitude, lon: gps.longitude };
  } catch {
    return null;
  }
}
