/**
 * Shrink a photo in the browser before upload.
 *
 * - Faster uploads on mobile data (a 6 MB phone photo becomes ~200 KB).
 * - Privacy: drawing onto a canvas drops all EXIF metadata (camera, date,
 *   GPS), so none of it ever leaves the device.
 * - The model only needs 224 px; 1280 px keeps plenty of detail.
 */
export const MAX_SIDE = 1280;
export const MAX_INPUT_BYTES = 30 * 1024 * 1024;

export function scaledSize(width: number, height: number, maxSide = MAX_SIDE) {
  const scale = Math.min(1, maxSide / Math.max(width, height));
  return { width: Math.round(width * scale), height: Math.round(height * scale) };
}

export async function prepareImage(file: Blob): Promise<Blob> {
  if (file.size > MAX_INPUT_BYTES) throw new Error("image_too_large");
  // imageOrientation applies the photo's rotation, so portraits stay upright.
  const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  try {
    const { width, height } = scaledSize(bitmap.width, bitmap.height);
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("unsupported");
    ctx.drawImage(bitmap, 0, 0, width, height);
    return await new Promise<Blob>((resolve, reject) =>
      canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("unsupported"))), "image/jpeg", 0.88),
    );
  } finally {
    bitmap.close();
  }
}
