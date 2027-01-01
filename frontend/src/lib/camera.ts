/**
 * Open the default camera. `onLost` is called if it stops by itself later, because it
 * was unplugged or the permission was withdrawn. A video element just freezes on its
 * last frame then, which looks like a camera that still works.
 * Stopping the tracks ourselves doesn't count, because browsers send no event for it.
 */
export async function openCamera(onLost: () => void): Promise<MediaStream> {
  const stream = await navigator.mediaDevices.getUserMedia({ video: true })
  for (const track of stream.getVideoTracks()) track.addEventListener('ended', onLost)
  return stream
}
