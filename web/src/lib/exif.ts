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

/**
 * Where and when a photo was taken, read on the device (Filmy Travel Wrapped).
 * Only the photo's hidden details are read; the picture itself is never
 * decoded, and nothing is sent anywhere.
 */
export async function readPhotoDetails(file: Blob): Promise<{ lat: number; lon: number; taken: Date | null } | null> {
  try {
    const exifr = await import("exifr");
    const data = (await exifr.parse(file, { gps: true, exif: true, tiff: false, xmp: false, icc: false, iptc: false })) as
      | { latitude?: number; longitude?: number; DateTimeOriginal?: Date; CreateDate?: Date }
      | undefined;
    const lat = data?.latitude;
    const lon = data?.longitude;
    if (typeof lat !== "number" || typeof lon !== "number" || !Number.isFinite(lat) || !Number.isFinite(lon)) return null;
    if (Math.abs(lat) > 90 || Math.abs(lon) > 180 || (lat === 0 && lon === 0)) return null;
    const when = data?.DateTimeOriginal ?? data?.CreateDate;
    return { lat, lon, taken: when instanceof Date && !Number.isNaN(when.getTime()) ? when : null };
  } catch {
    return null;
  }
}
