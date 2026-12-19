/**
 * Shrink a document photo in the browser before upload: phone photos are 3–8 MB, and the server only needs
 * 1600 px. Upright (EXIF orientation applied), re-encoded as JPEG, which also drops the photo's location data.
 * If the browser can't decode it (e.g. HEIC on desktop Chrome), the original file is sent and the server explains.
 */
export async function shrinkPhoto(file: Blob, maxSide = 1600): Promise<{ blob: Blob; filename: string }> {
  try {
    const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' })
    const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(bitmap.width * scale)
    canvas.height = Math.round(bitmap.height * scale)
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('no canvas')
    ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
    bitmap.close()
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.85))
    if (!blob) throw new Error('encode failed')
    return { blob, filename: 'document.jpg' }
  } catch {
    return { blob: file, filename: file instanceof File ? file.name : 'document' }
  }
}
