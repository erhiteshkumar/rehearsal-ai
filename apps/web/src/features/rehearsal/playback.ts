const LONGEST_CLIP_MS = 30_000;

/** Wait for a clip to end. Resolves early if it cannot play, so the Quick-Test never gets stuck. */
export function playbackEnded(audio: HTMLAudioElement, signal: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    if (signal.aborted || audio.ended || audio.error) return resolve();
    const done = () => {
      clearTimeout(timer);
      for (const event of ["ended", "error"]) audio.removeEventListener(event, done);
      signal.removeEventListener("abort", done);
      resolve();
    };
    const timer = setTimeout(done, LONGEST_CLIP_MS);
    for (const event of ["ended", "error"]) audio.addEventListener(event, done);
    signal.addEventListener("abort", done);
    audio.play().catch(done); // Autoplay may be blocked.
  });
}
