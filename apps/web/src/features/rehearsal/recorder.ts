import { useEffect, useRef, useState } from "react";

const SAMPLE_RATE = 16_000; // Recommended for Saaras.
const MAX_SECONDS = 28; // Stops just short of the server's 30-second limit.

/** Convert whatever the browser recorded to the 16-bit mono WAV the server can check. */
async function toWav(recording: Blob): Promise<Blob> {
  const context = new AudioContext();
  let decoded: AudioBuffer;
  try {
    decoded = await context.decodeAudioData(await recording.arrayBuffer());
  } finally {
    void context.close();
  }
  const offline = new OfflineAudioContext(1, Math.ceil(decoded.duration * SAMPLE_RATE), SAMPLE_RATE);
  const source = offline.createBufferSource();
  source.buffer = decoded;
  source.connect(offline.destination);
  source.start();
  const samples = (await offline.startRendering()).getChannelData(0);

  const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const ascii = (offset: number, text: string) =>
    [...text].forEach((char, index) => view.setUint8(offset + index, char.charCodeAt(0)));
  ascii(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  ascii(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // Mono
  view.setUint32(24, SAMPLE_RATE, true);
  view.setUint32(28, SAMPLE_RATE * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  ascii(36, "data");
  view.setUint32(40, samples.length * 2, true);
  samples.forEach((sample, index) =>
    view.setInt16(44 + index * 2, Math.max(-1, Math.min(1, sample)) * 0x7fff, true));
  return new Blob([view], { type: "audio/wav" });
}

function explain(cause: unknown): string {
  const name = cause instanceof DOMException ? cause.name : "";
  if (name === "NotAllowedError") return "Microphone access is blocked. Allow it in your browser, or type your reply.";
  if (name === "NotFoundError") return "No microphone was found. Type your reply instead.";
  return "Recording failed. Try again, or type your reply.";
}

export function useRecorder(onRecorded: (audio: Blob) => void) {
  const [recording, setRecording] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState("");
  const recorder = useRef<MediaRecorder | null>(null);
  const keep = useRef(false);
  const mounted = useRef(false);
  const starting = useRef(false);

  function stop(send: boolean) {
    keep.current = send;
    if (recorder.current?.state === "recording") recorder.current.stop();
  }

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      stop(false);
    };
  }, []);

  useEffect(() => {
    if (!recording) return;
    const start = performance.now();
    const timer = setInterval(() => {
      const seconds = (performance.now() - start) / 1000;
      setElapsed(Math.floor(seconds));
      if (seconds >= MAX_SECONDS) stop(true);
    }, 250);
    return () => clearInterval(timer);
  }, [recording]);

  async function start() {
    if (starting.current || recording) return;
    starting.current = true;
    setError("");
    let stream: MediaStream | undefined;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const release = () => stream?.getTracks().forEach((track) => track.stop());
      if (!mounted.current) return release();

      const chunks: Blob[] = [];
      const current = new MediaRecorder(stream);
      current.ondataavailable = (event) => chunks.push(event.data);
      current.onstop = async () => {
        release();
        if (!mounted.current) return;
        setRecording(false);
        if (!keep.current) return;
        try {
          const audio = await toWav(new Blob(chunks, { type: current.mimeType }));
          if (mounted.current) onRecorded(audio);
        } catch (cause) {
          if (mounted.current) setError(explain(cause));
        }
      };
      current.start();
      recorder.current = current;
      keep.current = false;
      setElapsed(0);
      setRecording(true);
    } catch (cause) {
      stream?.getTracks().forEach((track) => track.stop());
      if (mounted.current) setError(explain(cause));
    } finally {
      starting.current = false;
    }
  }

  return { recording, elapsed, error, start, stop, maxSeconds: MAX_SECONDS };
}
