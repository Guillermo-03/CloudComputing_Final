// Browser-side photo resize. Re-encoding through a canvas produces a fresh JPEG with
// no EXIF block at all, so camera GPS coordinates never leave the device.

export const MAX_EDGE = 1024
export const JPEG_QUALITY = 0.85

/** Scales (w, h) down to fit within max on the longest edge. Never upscales. */
export function fitWithin(width, height, max = MAX_EDGE) {
  const longest = Math.max(width, height)
  if (longest <= max) return { width, height }
  const scale = max / longest
  return { width: Math.round(width * scale), height: Math.round(height * scale) }
}

async function decode(file) {
  if (typeof createImageBitmap === 'function') {
    try {
      // 'from-image' applies the EXIF rotation before the EXIF block is dropped.
      return await createImageBitmap(file, { imageOrientation: 'from-image' })
    } catch {
      /* fall through to <img> decoding (e.g. older Safari) */
    }
  }
  const url = URL.createObjectURL(file)
  try {
    const img = new Image()
    img.decoding = 'async'
    img.src = url
    await img.decode()
    return img
  } finally {
    URL.revokeObjectURL(url)
  }
}

/** Returns a JPEG Blob at most MAX_EDGE px on its longest side. */
export async function resizeToJpeg(file, { max = MAX_EDGE, quality = JPEG_QUALITY } = {}) {
  if (!file?.type?.startsWith('image/')) throw new Error('Choose an image file.')
  const source = await decode(file)
  const { width, height } = fitWithin(source.width, source.height, max)
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d')
  ctx.fillStyle = '#ffffff' // transparent PNGs get a white background in JPEG
  ctx.fillRect(0, 0, width, height)
  ctx.imageSmoothingQuality = 'high'
  ctx.drawImage(source, 0, 0, width, height)
  source.close?.()
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', quality))
  if (!blob) throw new Error('Could not process that photo. Try another one.')
  return blob
}
