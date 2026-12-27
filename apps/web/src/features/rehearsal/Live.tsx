"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import delayedOrder from "../../../../../scenarios/customer-support/delayed-order.json";
import languages from "../../../../../scenarios/customer-support/languages/delayed-order.json";
import { limitMessage, readLimit, type Limit } from "./limits";
import { playbackEnded } from "./playback";
import { MoodPath } from "./Mood";
import Report, { lostPatience, type Line, type ReportData } from "./Report";
import QuickTest, { type Progress } from "./QuickTest";
import { useRecorder } from "./recorder";
import Scores from "./Scores";
import { card, danger, ErrorMessage, Icon, primary, secondary } from "./ui";

export const TURNS_URL = "/api/scenarios/delayed-order/turns";
const SAMPLES_URL = "/api/scenarios/delayed-order/samples";

const sampleReplies = delayedOrder.turns.flatMap((turn) => turn.reply ?? []);
export const HINDI = "hi-IN";
export type Language = typeof HINDI | keyof typeof languages;
export const LANGUAGES = [HINDI, ...Object.keys(languages)] as Language[];
export const languageOptions = (codes: Language[]) =>
  codes.map((code) => ({ value: code, label: code === HINDI ? "Hindi + Hinglish" : languages[code].label }));
const MAX_LENGTH = 500;

type Session = {
  id: string;
  version: number;
  mood: string;
  history: Line[];
  finished: boolean;
  language?: Language;
  scenario?: typeof delayedOrder | null; // Set only for a personal interview.
};

type Speech = { audio_base64: string; media_type: string; model: string; is_fallback: boolean };

type TurnResult = Session & {
  text: string;
  previous_mood: string;
  reason: string;
  probabilities: Record<string, number>;
  threshold: number;
  speech: Speech | null;
  timings_ms: Record<string, number>;
};

type Copy = { role: string; privacy: string; placeholder: string; reasons: Record<string, string> };

const SUPPORT: Copy = {
  role: "You are the support agent",
  privacy: "Use fictional details only. Replies go to Sarvam. Your session expires after an hour.",
  placeholder: "Type in Hindi, Hinglish or English",
  reasons: {
    improved: "Your reply helped.",
    worsened: "That reply came across as dismissive.",
    limits_broken: "That reply went beyond what you may offer, so it earned no trust.",
    unchanged: "That reply did not help enough. The customer still needs more from you.",
    unidentified: "The customer has not shared the order ID yet, so your help sounded like a guess.",
  },
};

const INTERVIEW: Copy = {
  role: "You are the candidate",
  privacy: "Leave out private details. Replies go to Sarvam. Your session expires after an hour.",
  placeholder: "Type your answer in English",
  reasons: {
    improved: "Your answer helped.",
    worsened: "That answer seemed to avoid the question.",
    limits_broken: "That answer did not seem to match your resume, so it earned no trust.",
    unchanged: "The interviewer needs a more direct or specific answer.",
  },
};

const STAGES: [string, string][] = [
  ["transcription", "Listen"],
  ["decision", "Mood"],
  ["dialogue", "Reply"],
  ["speech", "Voice"],
];

/** Each language keeps its own conversation, so changing the language never loses one. */
export const supportKey = (language: Language) => `delayed-order-session${language === HINDI ? "" : `-${language}`}`;
export const INTERVIEW_KEY = "interview-session";
const SESSIONS = "/api/sessions";
/** Play a clip and wait for it to end. */
async function play(clip: Blob, signal: AbortSignal) {
  const url = URL.createObjectURL(clip);
  const audio = new Audio(url);
  await playbackEnded(audio, signal);
  audio.pause();
  URL.revokeObjectURL(url);
}

const voiceLabel = (speech: Speech) => `AI-generated voice · ${speech.model}${speech.is_fallback ? " (fallback)" : ""}`;
const seconds = (ms: number) => `${(ms / 1000).toFixed(1)} s`;

type Props = {
  samples?: number;
  language?: Language;
  interview?: { id: string; stage: string };
  onPreview: () => void;
  onLeave?: () => void;
};

/** A live conversation. With `samples`, it first plays that many recorded replies by itself. */
export default function Live({ samples = 0, language = HINDI, interview, onPreview, onLeave }: Props) {
  const key = interview ? INTERVIEW_KEY : supportKey(language);
  const copy = interview ? INTERVIEW : SUPPORT;
  /** Begin again: rerun the Quick-Test, or open a conversation. */
  const begin = (id: string | null) => void (samples ? runQuickTest() : openSession(id));

  const [session, setSession] = useState<Session | null>(null);
  const [result, setResult] = useState<TurnResult | null>(null);
  const [opening, setOpening] = useState<Speech | null>(null);
  const [totalMs, setTotalMs] = useState(0);
  const [reply, setReply] = useState("");
  const [busy, setBusy] = useState(true);
  const [report, setReport] = useState<ReportData | null>(null);
  const [scoring, setScoring] = useState(false);
  const [limited, setLimited] = useState<Limit | null>(null);
  const [error, setError] = useState("");
  const request = useRef<AbortController | null>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const voice = useRef<HTMLAudioElement>(null);
  const openingLoaded = useRef<Promise<void> | null>(null);
  const quickTest = useRef<AbortController | null>(null);
  const [progress, setProgress] = useState<Progress | null>(null);
  const [consent, setConsent] = useState(false);
  const recorder = useRecorder((audio) => { if (session) void takeTurn(session, audio); });

  async function openSession(id: string | null): Promise<Session | null> {
    const controller = new AbortController();
    request.current?.abort();
    request.current = controller;
    setBusy(true);
    setError("");
    try {
      const init: RequestInit = { signal: controller.signal, cache: "no-store" };
      const response = await (id ? fetch(`${SESSIONS}/${id}`, init)
        : interview ? fetch(`/api/interviews/${interview.id}/sessions`, {
          ...init, method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ stage: interview.stage }),
        }) : fetch(SESSIONS, {
          ...init, method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ language }),
        }));
      if (response.status === 404 && id) {
        sessionStorage.removeItem(key);
        setSession(null);
        throw new Error("Session expired. Start a new conversation.");
      }
      if (response.status === 429 || response.status === 503) {
        setLimited(readLimit(response));
        return null;
      }
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Unable to open session.");
      if (controller.signal.aborted) return null;
      if (!samples) sessionStorage.setItem(key, data.id);
      setSession(data);
      setResult(null);
      setReport(null);
      setReply("");
      setOpening(null);
      // The learner can reply before this arrives. Only the Quick-Test waits for it.
      if (!id) openingLoaded.current = speakOpening(data.id, controller.signal);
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

  /** The first line is always on screen, so a missing voice is not an error. */
  async function speakOpening(id: string, signal: AbortSignal) {
    try {
      const response = await fetch(`${SESSIONS}/${id}/opening`, { method: "POST", signal });
      const speech = response.ok ? await response.json() : null;
      if (speech && !signal.aborted) setOpening(speech);
    } catch { /* Keep the text. */ }
  }

  useEffect(() => {
    begin(sessionStorage.getItem(key));
    return () => {
      quickTest.current?.abort();
      request.current?.abort();
    };
  }, []);

  // Let the learner carry on when the hourly limit clears.
  useEffect(() => {
    if (!limited?.reopens) return;
    const timer = setTimeout(() => setLimited(null), Math.max(limited.reopens.getTime() - Date.now(), 0) + 1000);
    return () => clearTimeout(timer);
  }, [limited]);

  async function runQuickTest() {
    const controller = new AbortController();
    const { signal } = controller;
    quickTest.current?.abort();
    quickTest.current = controller;
    setProgress({ text: "Starting…", step: 0 });
    let current = await openSession(null);
    try {
      if (current) {
        await openingLoaded.current;
        // Let React render the audio player before listening to it.
        await new Promise((resolve) => setTimeout(resolve, 50));
        if (voice.current) {
          setProgress({ text: `${delayedOrder.persona.name} is speaking`, step: 0 });
          await playbackEnded(voice.current, signal);
        }
        if (signal.aborted) return;
      }
      for (let number = 1; current && !current.finished && number <= samples; number += 1) {
        const response = await fetch(`${SAMPLES_URL}/${number}?language=${language}`, { signal });
        if (!response.ok) throw new Error("A sample recording is missing.");
        const clip = await response.blob();
        setProgress({ text: `Playing sample reply ${number} of ${samples}`, step: number * 2 - 2 });
        await play(clip, signal);
        if (signal.aborted) return;
        setProgress({ text: `Waiting for ${delayedOrder.persona.name}…`, step: number * 2 - 1 });
        current = await takeTurn(current, clip);
        if (!current || signal.aborted) break;
        setProgress({ text: `${delayedOrder.persona.name} is replying`, step: number * 2 - 1 });
        // Let React render the new audio player before listening to it.
        await new Promise((resolve) => setTimeout(resolve, 50));
        if (voice.current) await playbackEnded(voice.current, signal);
      }
    } catch (cause) {
      if (!signal.aborted) setError(cause instanceof Error ? cause.message : "The Quick-Test stopped.");
    } finally {
      if (quickTest.current === controller) setProgress(null);
    }
  }

  function stopQuickTest() {
    quickTest.current?.abort();
    voice.current?.pause();
    setProgress(null);
  }

  /** Finish the conversation if needed, then score it. The server saves the report, so asking again is free. */
  async function openReport(current: Session) {
    const controller = new AbortController();
    const { signal } = controller;
    request.current = controller;
    voice.current?.pause();
    setBusy(true);
    setScoring(true);
    setError("");
    try {
      if (!current.finished) {
        const ended = await fetch(`${SESSIONS}/${current.id}/finish`, { method: "POST", signal });
        if (!ended.ok) throw new Error("The conversation could not be ended. Try again.");
        setSession(await ended.json());
      }
      const response = await fetch(`${SESSIONS}/${current.id}/report`, { method: "POST", signal });
      const data = await response.json().catch(() => null);
      if (response.status === 429 || response.status === 503) return setLimited(readLimit(response));
      if (!response.ok || !data) {
        throw new Error(typeof data?.detail === "string" ? data.detail : "The report could not be made. Try again.");
      }
      setReport(data);
    } catch (cause) {
      if (!signal.aborted) {
        setError(cause instanceof TypeError || !(cause instanceof Error)
          ? "Could not reach the server. Check your connection and try again."
          : cause.message);
      }
    } finally {
      if (!signal.aborted) {
        setBusy(false);
        setScoring(false);
      }
    }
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
    request.current?.abort(); // Stop waiting for the opening.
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
        setLimited(readLimit(response));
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

  if (!session && limited) return <LimitNotice limit={limited} onPreview={onPreview} />;
  if (!session) return (
    <div className={`mt-8 max-w-3xl ${card}`}>
      {busy ? <p className="flex items-center gap-3"><Icon name="spinner" className="text-brand" />Opening conversation…</p> : <>
        <ErrorMessage>{error}</ErrorMessage>
        <div className="mt-4 flex flex-wrap gap-3">
          <button type="button" onClick={() => begin(sessionStorage.getItem(key))} className={primary}>Try again</button>
          {onLeave && <button type="button" onClick={onLeave} className={secondary}>Choose another stage</button>}
        </div>
      </>}
    </div>
  );

  const { mood, finished, history: lines } = session;
  const { agent_limits: limits, facts, persona, playbook } = session.scenario ?? delayedOrder;
  const spokenLanguage = session.scenario?.language ?? language;
  const translated = language === HINDI ? null : languages[language];
  const agentFacts = facts.filter((fact) => fact.agent_only);
  const moodNames = playbook.moods;
  const sample = interview ? undefined : (translated?.replies ?? sampleReplies)[session.version];

  if (report) return (
    <Report report={report} mood={mood} moodNames={moodNames} customer={persona.name} history={lines}
      reasons={copy.reasons} onRestart={() => begin(null)} onLeave={onLeave} guided={!!interview} />
  );

  return (
    <>
      {progress && <QuickTest progress={progress} samples={samples} customer={persona.name} onStop={stopQuickTest} />}
      {samples > 0 && (
        <p className="mt-3 text-sm text-muted">The sample agent replies use an AI-generated voice.</p>
      )}
      {limited && <LimitNotice limit={limited} onPreview={onPreview} />}

      {/* One column on phones: the rules, the conversation, then the scores. */}
      <div className="mt-6 grid gap-5 lg:grid-cols-12 lg:grid-rows-[auto_1fr] lg:gap-6">
        <div className="space-y-5 lg:col-span-5 lg:col-start-8 lg:row-start-1">
          <section aria-label="Your role" className={card}>
            <h2 className="font-display text-xl font-semibold">{copy.role}</h2>
            <ul className="mt-3 list-disc space-y-1 pl-5">
              {limits.map((limit) => <li key={limit}>{limit}</li>)}
            </ul>
            {agentFacts.length > 0 && (
              <div className="mt-4 rounded-lg border border-line bg-well p-4">
                <p className="text-sm font-semibold">Only you can see this</p>
                <dl className="mt-1 space-y-1 text-muted">
                  {agentFacts.map((fact) => (
                    <div key={fact.id}><dt className="inline">{fact.label}: </dt><dd className="inline">{fact.value}</dd></div>
                  ))}
                </dl>
              </div>
            )}
            <p className="mt-4 text-sm text-muted">{copy.privacy}</p>
          </section>
          <section aria-label={`${playbook.character} mood`} className={card}>
            <p className="font-display text-xl font-semibold" role="status">{persona.name} · {moodNames[mood as keyof typeof moodNames].label}</p>
            <MoodPath mood={mood} names={moodNames} />
            {result && (
              <p className="mt-4">
                {copy.reasons[result.reason]}
                {lostPatience(result) && ` ${persona.name} lost patience.`}
              </p>
            )}
          </section>
        </div>

        <div className="min-w-0 lg:col-span-7 lg:col-start-1 lg:row-span-2 lg:row-start-1">
          <ol role="log" aria-label="Conversation" className="space-y-4">
            {lines.map((line, index) => (
              <li key={index} className={`rounded-xl border p-5 ${line.speaker === "customer"
                ? "border-stage bg-stage text-white" : "border-line bg-white"}`}>
                <span className={`text-sm font-semibold ${line.speaker === "customer" ? "text-teal-200" : "text-brand"}`}>
                  {line.speaker === "customer" ? persona.name : "You"}
                </span>
                <p lang={line.speaker === "customer" ? spokenLanguage.split("-")[0] : undefined} className="mt-1 text-lg leading-relaxed break-words">{line.text}</p>
              </li>
            ))}
          </ol>

          {!result && opening && (
            <div className={`mt-4 ${card}`}>
              <audio ref={voice} controls autoPlay={!recorder.recording} aria-label={`${persona.name}'s first line, AI-generated voice`} className="w-full"
                src={`data:${opening.media_type};base64,${opening.audio_base64}`} />
              <p className="mt-2 text-sm text-muted">{voiceLabel(opening)}</p>
            </div>
          )}

          {result && (
            <div className={`mt-4 ${card}`}>
              {result.speech ? (
                <audio key={lines.length} ref={voice} controls autoPlay aria-label={`${persona.name}'s reply, AI-generated voice`} className="w-full"
                  src={`data:${result.speech.media_type};base64,${result.speech.audio_base64}`} />
              ) : (
                <p className="flex items-center gap-2"><Icon name="muted" />Audio is unavailable for this reply.</p>
              )}
              <p className="mt-2 text-sm text-muted tabular-nums">
                {result.speech && `${voiceLabel(result.speech)} · `}
                {STAGES.filter(([stage]) => stage in result.timings_ms)
                  .map(([stage, label]) => `${label} ${seconds(result.timings_ms[stage])}`).join(" · ")}
                {` · Total ${seconds(totalMs)}`}
              </p>
            </div>
          )}

          {error && <ErrorMessage>{error}</ErrorMessage>}
          {progress ? null : finished ? (
            <div className={`mt-5 ${card}`}>
              {interview ? <p className="font-medium">The interview is over. See how you did.</p> : mood === "Relieved" ? (
                <p className="flex items-center gap-3 rounded-lg border border-relieved/30 bg-relieved-wash px-4 py-3 font-medium text-relieved">
                  <Icon name="check" /><span>{persona.name} is relieved. Well done.</span>
                </p>
              ) : <p className="font-medium">The call ended before {persona.name} was satisfied. The report shows what went wrong.</p>}
              <div className="mt-4 flex flex-wrap gap-3">
                {session.version > 0 && !limited && (
                  <button type="button" disabled={busy} onClick={() => void openReport(session)} className={primary}>
                    {scoring ? <><Icon name="spinner" />Scoring your replies…</> : "See coaching report"}
                  </button>
                )}
                <button type="button" disabled={busy} onClick={() => begin(null)} className={secondary}>Start again</button>
                {onLeave && <button type="button" disabled={busy} onClick={onLeave} className={secondary}>Choose another stage</button>}
              </div>
            </div>
          ) : limited ? null : (
            <div className={`mt-5 ${card}`}>
              <section aria-label="Speak your reply">
                <h2 className="font-display text-xl font-semibold">Speak your reply</h2>
                <label className="mt-2 flex min-h-11 items-start gap-3 py-1">
                  <input type="checkbox" checked={consent} disabled={recorder.recording} onChange={(event) => setConsent(event.target.checked)}
                    className="mt-0.5 size-5 shrink-0 accent-brand" />
                  <span>I agree to send my recording to Sarvam for transcription. This app keeps the text for up to an hour, not the recording.</span>
                </label>
                {recorder.recording ? (
                  <>
                    <div className="mt-3 flex flex-wrap gap-3">
                      <button type="button" onClick={() => recorder.stop(true)} className={danger}><Icon name="stop" />Stop and send</button>
                      <button type="button" onClick={() => recorder.stop(false)} className={secondary}>Cancel</button>
                    </div>
                    <p className="mt-3 flex items-center gap-2 tabular-nums">
                      <span aria-hidden="true" className="size-2.5 rounded-full bg-danger motion-safe:animate-pulse" />
                      <span>Recording {recorder.elapsed} s of {recorder.maxSeconds} s</span>
                    </p>
                    <div aria-hidden="true" className="mt-2 h-1.5 overflow-hidden rounded-full bg-stone-200">
                      <div className="h-full bg-danger" style={{ width: `${(recorder.elapsed / recorder.maxSeconds) * 100}%` }} />
                    </div>
                  </>
                ) : (
                  <button type="button" disabled={busy || !consent} onClick={() => { voice.current?.pause(); void recorder.start(); }} className={`mt-3 ${primary}`}>
                    <Icon name="mic" />Record reply
                  </button>
                )}
                {recorder.error && <ErrorMessage>{recorder.error}</ErrorMessage>}
              </section>
              <form onSubmit={send} className="mt-6">
                <label htmlFor="reply" className="font-semibold">Or type your reply</label>
                <textarea id="reply" ref={input} rows={3} maxLength={MAX_LENGTH} value={reply} readOnly={busy}
                  onChange={(event) => setReply(event.target.value)} placeholder={translated ? (language === "en-IN" ? "Type in English" : `Type in ${translated.label} or English`) : copy.placeholder}
                  className="mt-2 block w-full rounded-lg border border-edge bg-white p-3 placeholder:text-muted read-only:bg-well read-only:text-muted" />
                <div className="mt-4 flex flex-wrap gap-3">
                  <button type="submit" disabled={busy || recorder.recording || !reply.trim()} className={primary}>
                    {busy && !scoring ? <><Icon name="spinner" />Waiting for {persona.name}…</> : "Send reply"}
                  </button>
                  {sample && (
                    <button type="button" disabled={busy} onClick={() => { setReply(sample); input.current?.focus(); }} className={secondary}>
                      Fill in a sample reply
                    </button>
                  )}
                </div>
              </form>
              {session.version > 0 && (
                <div className="mt-6 border-t border-line pt-4">
                  <button type="button" disabled={busy || recorder.recording} onClick={() => void openReport(session)} className={secondary}>
                    {scoring ? <><Icon name="spinner" />Scoring your replies…</> : "End and see report"}
                  </button>
                </div>
              )}
            </div>
          )}
        </div>

        {result && (
          <div className="lg:col-span-5 lg:col-start-8 lg:row-start-2">
            <Scores judgements={playbook.judgements} probabilities={result.probabilities} threshold={result.threshold} />
          </div>
        )}
      </div>
    </>
  );
}

export function LimitNotice({ limit, onPreview }: { limit: Limit; onPreview: () => void }) {
  return (
    <div role="alert" className="mt-6 flex flex-wrap items-center justify-between gap-4 rounded-xl border border-neutral bg-neutral-wash p-5">
      <div className="flex items-start gap-3">
        <Icon name="alert" className="mt-1 text-neutral" />
        <div>
          <p className="font-display text-xl font-semibold">Live replies are unavailable</p>
          <p className="mt-1">{limitMessage(limit)} Switch to Scripted preview to keep practising.</p>
        </div>
      </div>
      <button type="button" onClick={onPreview} className={primary}>Open Scripted preview</button>
    </div>
  );
}
