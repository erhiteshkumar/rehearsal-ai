"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import scenario from "../../../../../scenarios/customer-support/delayed-order.json";
import { playbackEnded } from "./playback";
import { useRecorder } from "./recorder";
import Scores from "./Scores";

export const TURNS_URL = "/api/scenarios/delayed-order/turns";
const SAMPLES_URL = "/api/scenarios/delayed-order/samples";

const { agent_limits: limits, facts, persona, turns } = scenario;
const agentFacts = facts.filter((fact) => fact.agent_only);
const sampleReplies = turns.flatMap((turn) => turn.reply ?? []);
const MAX_LENGTH = 500;

type Line = { speaker: "customer" | "agent"; text: string };

type Session = {
  id: string;
  version: number;
  mood: string;
  history: Line[];
  finished: boolean;
};

type TurnResult = Session & {
  text: string;
  previous_mood: string;
  reason: string;
  probabilities: Record<string, number>;
  threshold: number;
  speech: { audio_base64: string; media_type: string; model: string; is_fallback: boolean } | null;
  timings_ms: Record<string, number>;
};

const REASONS: Record<string, string> = {
  improved: "Your reply helped.",
  worsened: "That reply came across as dismissive.",
  limits_broken: "That reply went beyond what you may offer, so it earned no trust.",
  unchanged: "The customer still needs more from you.",
};

const STAGES: [string, string][] = [
  ["transcription", "Listen"],
  ["decision", "Mood"],
  ["dialogue", "Reply"],
  ["speech", "Voice"],
];

const SESSION_KEY = "delayed-order-session";
const SESSIONS = "/api/sessions";
/** Play a clip and wait for it to end. */
async function play(clip: Blob, signal: AbortSignal) {
  const url = URL.createObjectURL(clip);
  const audio = new Audio(url);
  await playbackEnded(audio, signal);
  audio.pause();
  URL.revokeObjectURL(url);
}

const seconds = (ms: number) => `${(ms / 1000).toFixed(1)} s`;

/** A live conversation. With `samples`, it first plays that many recorded replies by itself. */
export default function Live({ samples = 0 }: { samples?: number }) {
  /** Begin again: rerun the Quick-Test, or open a conversation. */
  const begin = (id: string | null) => void (samples ? runQuickTest() : openSession(id));

  const [session, setSession] = useState<Session | null>(null);
  const [result, setResult] = useState<TurnResult | null>(null);
  const [totalMs, setTotalMs] = useState(0);
  const [reply, setReply] = useState("");
  const [busy, setBusy] = useState(true);
  const [limited, setLimited] = useState(false);
  const [error, setError] = useState("");
  const request = useRef<AbortController | null>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const voice = useRef<HTMLAudioElement>(null);
  const quickTest = useRef<AbortController | null>(null);
  const [progress, setProgress] = useState("");
  const [consent, setConsent] = useState(false);
  const recorder = useRecorder((audio) => { if (session) void takeTurn(session, audio); });

  async function openSession(id: string | null): Promise<Session | null> {
    const controller = new AbortController();
    request.current?.abort();
    request.current = controller;
    setBusy(true);
    setError("");
    try {
      const response = await fetch(id ? SESSIONS + "/" + id : SESSIONS, {
        method: id ? "GET" : "POST", signal: controller.signal, cache: "no-store",
      });
      if (response.status === 404 && id) {
        sessionStorage.removeItem(SESSION_KEY);
        setSession(null);
        throw new Error("Session expired. Start a new conversation.");
      }
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Unable to open session.");
      if (controller.signal.aborted) return null;
      if (!samples) sessionStorage.setItem(SESSION_KEY, data.id);
      setSession(data);
      setResult(null);
      setReply("");
      return data;
    } catch (cause) {
      if (!controller.signal.aborted) {
        setError(cause instanceof Error ? cause.message : "Unable to open session.");
      }
      return null;
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  useEffect(() => {
    begin(sessionStorage.getItem(SESSION_KEY));
    return () => {
      quickTest.current?.abort();
      request.current?.abort();
    };
  }, []);

  async function runQuickTest() {
    const controller = new AbortController();
    const { signal } = controller;
    quickTest.current?.abort();
    quickTest.current = controller;
    setProgress("Starting…");
    let current = await openSession(null);
    try {
      for (let number = 1; current && !current.finished && number <= samples; number += 1) {
        const response = await fetch(`${SAMPLES_URL}/${number}`, { signal });
        if (!response.ok) throw new Error("A sample recording is missing.");
        const clip = await response.blob();
        setProgress(`Playing sample reply ${number} of ${samples}`);
        await play(clip, signal);
        if (signal.aborted) return;
        setProgress(`Waiting for ${persona.name}…`);
        current = await takeTurn(current, clip);
        if (!current || signal.aborted) break;
        setProgress(`${persona.name} is replying`);
        // Let React render the new audio player before listening to it.
        await new Promise((resolve) => setTimeout(resolve, 50));
        if (voice.current) await playbackEnded(voice.current, signal);
      }
    } catch (cause) {
      if (!signal.aborted) setError(cause instanceof Error ? cause.message : "The Quick-Test stopped.");
    } finally {
      if (quickTest.current === controller) setProgress("");
    }
  }

  function stopQuickTest() {
    quickTest.current?.abort();
    voice.current?.pause();
    setProgress("");
  }

  function send(event: FormEvent) {
    event.preventDefault();
    const text = reply.trim();
    if (text && !busy && session && !session.finished) void takeTurn(session, text);
  }

  /** Send a typed reply or a WAV recording. Returns the updated session, or null if the turn failed. */
  async function takeTurn(current: Session, message: string | Blob): Promise<Session | null> {
    const spoken = typeof message !== "string";
    const url = `${SESSIONS}/${current.id}/turns`;
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    setError("");
    const start = performance.now();
    try {
      const response = await fetch(spoken ? `${url}/audio?version=${current.version}` : url, {
        method: "POST",
        headers: { "content-type": spoken ? "audio/wav" : "application/json" },
        body: spoken ? message : JSON.stringify({ version: current.version, reply: message }),
        signal: controller.signal,
      });
      const data = await response.json().catch(() => null);
      if (response.status === 429 || response.status === 503) {
        setLimited(true);
        setError("Live replies are unavailable. Switch to Scripted preview to keep practising.");
        return null;
      }
      if (response.status === 409 || response.status === 404) {
        await openSession(current.id);
        return null;
      }
      if (!response.ok || !data) {
        throw new Error(typeof data?.detail === "string" ? data.detail : "The live turn failed. Try again.");
      }
      setTotalMs(performance.now() - start);
      setSession(data);
      setResult(data);
      if (!spoken) setReply("");
      return data;
    } catch (cause) {
      if (!controller.signal.aborted) {
        setError(cause instanceof TypeError || !(cause instanceof Error)
          ? "Could not reach the server. Check your connection and try again."
          : cause.message);
      }
      return null;
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  if (!session) return (
    <div className="mt-8">
      {busy ? <p>Opening conversation…</p> : <>
        <p role="alert">{error}</p>
        <button onClick={() => begin(sessionStorage.getItem(SESSION_KEY))}>Try again</button>
      </>}
    </div>
  );

  const { mood, finished, history: lines } = session;
  const sample = sampleReplies[session.version];

  return (
    <div className="mt-8">
      <div className="rounded-2xl border border-stone-300 p-5">
        <p className="font-semibold">You are the support agent</p>
        <p className="mt-1 text-sm">Use fictional details only. Replies go to Sarvam.
          Your session expires after an hour.</p>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-stone-700">
          {limits.map((limit) => <li key={limit}>{limit}</li>)}
        </ul>
        {agentFacts.length > 0 && (
          <>
            <p className="mt-4 font-semibold">Only you can see this</p>
            <dl className="mt-2 space-y-1 text-stone-700">
              {agentFacts.map((fact) => (
                <div key={fact.id}><dt className="inline">{fact.label}: </dt><dd className="inline">{fact.value}</dd></div>
              ))}
            </dl>
          </>
        )}
      </div>

      {samples > 0 && (
        <p className="mt-4 text-sm text-stone-600">The sample agent replies use an AI-generated voice.</p>
      )}

      <p className="mt-7 font-semibold" role="status">{persona.name} · {mood}</p>
      {result && <p className="mt-1 text-stone-700">{REASONS[result.reason]}</p>}
      {result && <Scores probabilities={result.probabilities} threshold={result.threshold} />}

      <ol role="log" aria-label="Conversation" className="mt-4 space-y-3">
        {lines.map((line, index) => (
          <li key={index} className={line.speaker === "customer"
            ? "mr-8 rounded-2xl bg-teal-950 p-5 text-white"
            : "ml-8 rounded-2xl border border-teal-600 p-5"}>
            <span className={`text-sm ${line.speaker === "customer" ? "text-teal-100" : "text-stone-600"}`}>
              {line.speaker === "customer" ? persona.name : "You"}
            </span>
            <p lang={line.speaker === "customer" ? "hi" : undefined} className="mt-1 text-lg leading-snug break-words">{line.text}</p>
          </li>
        ))}
      </ol>

      {result && (
        <div className="mt-4">
          {result.speech ? (
            <audio key={lines.length} ref={voice} controls autoPlay aria-label={`${persona.name}'s reply, AI-generated voice`} className="w-full"
              src={`data:${result.speech.media_type};base64,${result.speech.audio_base64}`} />
          ) : (
            <p className="text-stone-700">Audio is unavailable for this reply.</p>
          )}
          <p className="mt-2 text-sm text-stone-600">
            {result.speech && `AI-generated voice · ${result.speech.model}${result.speech.is_fallback ? " (fallback)" : ""} · `}
            {STAGES.filter(([stage]) => stage in result.timings_ms)
              .map(([stage, label]) => `${label} ${seconds(result.timings_ms[stage])}`).join(" · ")}
            {` · Total ${seconds(totalMs)}`}
          </p>
        </div>
      )}

      {progress && (
        <div className="mt-7 flex flex-wrap items-center gap-3 rounded-2xl border border-teal-600 p-5">
          <p className="grow"><strong>Judge Quick-Test</strong> · <span data-testid="quick-progress">{progress}</span></p>
          <button type="button" onClick={stopQuickTest} className="cursor-pointer rounded-lg border border-teal-800 px-4 py-2 font-semibold text-teal-900 focus-visible:outline-2 focus-visible:outline-offset-4">
            Stop and take over
          </button>
        </div>
      )}
      {error && <p role="alert" className="mt-2 text-red-800">{error}</p>}
      {progress ? null : finished ? (
        <div className="mt-7">
          <p className="font-semibold">
            {mood === "Relieved" ? `${persona.name} is relieved. Well done.` : "That was the last reply for this conversation."}
          </p>
          <button type="button" disabled={busy} onClick={() => begin(null)} className="mt-4 cursor-pointer rounded-lg bg-teal-800 px-5 py-3 font-semibold text-white hover:bg-teal-900 focus-visible:outline-2 focus-visible:outline-offset-4">
            Start again
          </button>
        </div>
      ) : limited ? null : (
        <>
        <section aria-label="Speak your reply" className="mt-7">
          <p className="font-semibold">Speak your reply</p>
          <label className="mt-2 flex items-start gap-2 text-sm text-stone-700">
            <input type="checkbox" checked={consent} disabled={recorder.recording} onChange={(event) => setConsent(event.target.checked)} className="mt-1" />
            <span>I agree to send my recording to Sarvam for transcription. This app keeps the text for up to an hour, not the recording.</span>
          </label>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            {recorder.recording ? (
              <>
                <button type="button" onClick={() => recorder.stop(true)} className="cursor-pointer rounded-lg bg-red-800 px-5 py-3 font-semibold text-white hover:bg-red-900 focus-visible:outline-2 focus-visible:outline-offset-4">
                  Stop and send
                </button>
                <button type="button" onClick={() => recorder.stop(false)} className="cursor-pointer rounded-lg border border-stone-500 px-5 py-3 font-semibold focus-visible:outline-2 focus-visible:outline-offset-4">
                  Cancel
                </button>
                <span className="text-stone-700">Recording {recorder.elapsed} s of {recorder.maxSeconds} s</span>
              </>
            ) : (
              <button type="button" disabled={busy || !consent} onClick={() => { voice.current?.pause(); void recorder.start(); }}
                className="cursor-pointer rounded-lg bg-teal-800 px-5 py-3 font-semibold text-white hover:bg-teal-900 disabled:cursor-not-allowed disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-4">
                {busy ? `Waiting for ${persona.name}…` : "Record reply"}
              </button>
            )}
          </div>
          {recorder.error && <p role="alert" className="mt-2 text-red-800">{recorder.error}</p>}
        </section>
        <form onSubmit={send} className="mt-7">
          <label htmlFor="reply" className="font-semibold">Or type your reply</label>
          <textarea id="reply" ref={input} rows={3} maxLength={MAX_LENGTH} value={reply} readOnly={busy}
            onChange={(event) => setReply(event.target.value)} placeholder="Type in Hindi, Hinglish or English"
            className="mt-2 block w-full rounded-lg border border-stone-400 bg-white p-3 focus-visible:outline-2 focus-visible:outline-teal-800" />

          <div className="mt-4 flex flex-wrap gap-3">
            <button type="submit" disabled={busy || recorder.recording || !reply.trim()} className="cursor-pointer rounded-lg bg-teal-800 px-5 py-3 font-semibold text-white hover:bg-teal-900 disabled:cursor-not-allowed disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-4">
              {busy ? `Waiting for ${persona.name}…` : "Send reply"}
            </button>
            {sample && (
              <button type="button" disabled={busy} onClick={() => { setReply(sample); input.current?.focus(); }}
                className="cursor-pointer rounded-lg border border-teal-800 px-5 py-3 font-semibold text-teal-900 disabled:cursor-not-allowed disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-4">
                Fill in a sample reply
              </button>
            )}
          </div>
        </form>
        </>
      )}
    </div>
  );
}
