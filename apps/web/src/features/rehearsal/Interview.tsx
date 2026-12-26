"use client";

import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import Details, { type Draft, type Job, type Resume } from "./Details";
import { limitMessage, readLimit } from "./limits";
import Live, { INTERVIEW_KEY } from "./Live";
import { card, ErrorMessage, Icon, primary, ScoreRing, secondary, type IconName } from "./ui";

type Result = "shown" | "partly" | "missing";
type Data = {
  id: string;
  status: "reading" | "ready" | "failed";
  resume: Resume | null;
  job: Job | null;
  match: { score: number; evidence: { requirement: Job["requirements"][number]; result: Result; quote: string | null }[] } | null;
  stages: { id: string; label: string; covers: string[] }[];
};

const API = "/api/interviews";
const SAVED = "interview";
const SAMPLE = "sample";
const POLL_MS = 5000;
const MAX_POLLS = 36; // Three minutes.
const MAX_BYTES = 5 * 1024 * 1024;
const TYPES: Record<string, string> = {
  pdf: "application/pdf",
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  png: "image/png",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
};
const MIN_JOB = 40;
const field = "mt-2 block w-full rounded-lg border border-edge bg-white p-3 placeholder:text-muted";
const heading = "font-display text-xl font-semibold";

const RESULTS: Record<Result, { label: string; icon: IconName; colour: string }> = {
  shown: { label: "Shown", icon: "check", colour: "text-relieved" },
  partly: { label: "Partly shown", icon: "level", colour: "text-neutral" },
  missing: { label: "Not found", icon: "alert", colour: "text-frustrated" },
};

async function call(path: string, init?: RequestInit): Promise<Data> {
  let response: Response;
  try {
    response = await fetch(API + path, { cache: "no-store", ...init });
  } catch (cause) {
    if (init?.signal?.aborted) throw cause;
    throw new Error("Could not reach the server. Check your connection and try again.");
  }
  const data = await response.json().catch(() => null);
  if (response.status === 404) sessionStorage.removeItem(SAVED);
  if (!response.ok || !data) {
    if (response.status === 429 && response.headers.has("retry-after")) throw new Error(`${limitMessage(readLimit(response))} Try the sample resume.`);
    throw new Error(typeof data?.detail === "string" ? data.detail : "Something went wrong. Try again.");
  }
  return data;
}

const send = (path: string, body: unknown) =>
  call(path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });

/** Resume and job in, match score out, then one interview stage at a time. */
export default function Interview({ live, onPreview }: { live: boolean; onPreview: () => void }) {
  const [data, setData] = useState<Data | null>(null);
  const [stage, setStage] = useState("");
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [polls, setPolls] = useState(0);
  const [jobText, setJobText] = useState("");

  /** Keep whichever parts have arrived, because the resume and the job are read at the same time. */
  const merge = (next: Data) => setData((old) => (old?.id === next.id
    ? { ...next, resume: next.resume ?? old.resume, job: next.job ?? old.job } : next));

  async function run(task: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await task();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  }

  const save = (id: string, chosen = "") => sessionStorage.setItem(SAVED, JSON.stringify({ id, stage: chosen }));

  // Return to the same place after a reload.
  useEffect(() => {
    const saved = JSON.parse(sessionStorage.getItem(SAVED) ?? "null");
    if (saved) void run(async () => { setData(await call(`/${saved.id}`)); setStage(saved.stage); });
  }, []);

  const reading = data?.status === "reading";
  useEffect(() => {
    if (!reading || !data || polls >= MAX_POLLS) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        merge(await call(`/${data.id}`, { signal: controller.signal }));
        setError("");
      } catch (cause) {
        if (controller.signal.aborted) return;
        setError(cause instanceof Error ? cause.message : "Something went wrong. Try again.");
      }
      setPolls((count) => count + 1);
    }, POLL_MS);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [reading, data?.id, polls]);

  const readJob = async (id: string) => merge(await send(`/${id}/job`, { text: jobText.trim() }));

  const upload = (file: File, type: string) => run(async () => {
    const started = await call("?consent=yes", { method: "POST", headers: { "content-type": type }, body: file });
    save(started.id);
    setPolls(0);
    setData(started);
    await readJob(started.id);
  });

  const openSample = () => run(async () => {
    setData(await call(`/${SAMPLE}`));
    save(SAMPLE);
  });

  const check = (draft: Draft) => run(async () => {
    setData(await send(`/${data!.id}/match`, draft));
    setEditing(false);
  });

  function choose(chosen: string) {
    if (chosen) sessionStorage.removeItem(INTERVIEW_KEY);
    save(data!.id, chosen);
    setStage(chosen);
  }

  function restart() {
    sessionStorage.removeItem(SAVED);
    setData(null);
    setEditing(false);
    setError("");
  }

  if (data && stage) {
    return <Live key={stage} interview={{ id: data.id, stage }} onPreview={onPreview} onLeave={() => choose("")} />;
  }

  const message = error && <ErrorMessage>{error}</ErrorMessage>;

  if (!data) return <Setup {...{ live, busy, jobText, setJobText }} error={message} onUpload={upload} onSample={openSample} />;

  if (data.status === "failed") return (
    <div className={`mt-8 max-w-3xl ${card}`}>
      <ErrorMessage>We could not find any skills or experience in that file. Try a clearer copy, or a PDF or Word file.</ErrorMessage>
      <button type="button" onClick={restart} className={`mt-4 ${primary}`}>Upload another file</button>
    </div>
  );

  if (data.match && !editing) return (
    <Match data={data} live={live} onStage={choose} onEdit={data.id === SAMPLE ? undefined : () => setEditing(true)} onRestart={restart} />
  );

  if (data.resume && data.job) return (
    <Details resume={data.resume} job={data.job} busy={busy} error={message} onCheck={check} onRestart={restart} />
  );

  // Still waiting for the resume, the job or both.
  const stuck = reading && polls >= MAX_POLLS;
  return (
    <section aria-label="Reading your details" className={`mt-8 max-w-3xl ${card}`}>
      <h2 className={heading}>Reading your details</h2>
      <ul className="mt-4 space-y-2" aria-live="polite">
        <Step done={!!data.resume} waiting={!stuck}>Resume, read by Sarvam Document AI</Step>
        <Step done={!!data.job} waiting={busy}>Job requirements, listed by Sarvam 105B</Step>
      </ul>
      {stuck && <p className="mt-4">This is taking longer than usual.</p>}
      {message}
      {!data.job && !busy && (
        <>
          <label htmlFor="job-again" className="mt-4 block font-semibold">Job requirements</label>
          <textarea id="job-again" rows={6} maxLength={6000} value={jobText} onChange={(event) => setJobText(event.target.value)} className={field} />
        </>
      )}
      <div className="mt-4 flex flex-wrap gap-3">
        {!data.job && !busy && (
          <button type="button" disabled={jobText.trim().length < MIN_JOB} onClick={() => void run(() => readJob(data.id))} className={primary}>
            Read the job requirements
          </button>
        )}
        {stuck && <button type="button" onClick={() => setPolls(0)} className={secondary}>Keep checking</button>}
        <button type="button" onClick={restart} className={secondary}>Start over</button>
      </div>
    </section>
  );
}

function Step({ done, waiting, children }: { done: boolean; waiting: boolean; children: string }) {
  return (
    <li className="flex items-center gap-3">
      <Icon name={done ? "check" : waiting ? "spinner" : "circle"} className="text-brand" />
      <span>{children}</span>
      <span className="text-sm text-muted">{done ? "Done" : waiting ? "Reading…" : "Waiting"}</span>
    </li>
  );
}

function Setup({ live, busy, jobText, setJobText, error, onUpload, onSample }: {
  live: boolean; busy: boolean; jobText: string; setJobText: (text: string) => void; error: ReactNode;
  onUpload: (file: File, type: string) => void; onSample: () => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [consent, setConsent] = useState(false);
  const type = file ? TYPES[file.name.split(".").pop()!.toLowerCase()] : undefined;
  const problem = !file ? "" : !type ? "Choose a PDF, Word (.docx), PNG or JPG file." : file.size > MAX_BYTES ? "Choose a file under 5 MB." : "";
  const ready = live && !!file && !!type && !problem && consent && jobText.trim().length >= MIN_JOB;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (ready && !busy) onUpload(file, type);
  }

  return (
    <div className="mt-8 grid gap-6 lg:grid-cols-12">
      <form onSubmit={submit} aria-label="Your resume and job" className={`lg:col-span-7 ${card}`}>
        <h2 className={heading}><label htmlFor="resume">1. Upload your resume</label></h2>
        <p id="resume-help" className="mt-1 text-sm text-muted">PDF, Word (.docx), PNG or JPG. Up to 5 pages and 5 MB.</p>
        <input id="resume" type="file" accept=".pdf,.docx,.png,.jpg,.jpeg" aria-describedby="resume-help" disabled={!live || busy}
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          className={`${field} file:mr-4 file:cursor-pointer file:rounded-md file:border-0 file:bg-brand file:px-4 file:py-2 file:font-semibold file:text-white disabled:bg-well disabled:text-muted`} />
        {problem && <ErrorMessage>{problem}</ErrorMessage>}

        <h2 className={`mt-6 ${heading}`}><label htmlFor="job">2. Paste the job requirements</label></h2>
        <textarea id="job" rows={7} maxLength={6000} value={jobText} disabled={!live || busy} onChange={(event) => setJobText(event.target.value)}
          placeholder="Paste the job title and what the job asks for" className={`${field} disabled:bg-well`} />

        <div className="mt-6 rounded-lg border border-line bg-well p-4">
          <p className="font-semibold">Before you upload</p>
          <p className="mt-1">Your file goes to Sarvam, which may keep it for up to 45 days. Remove your phone number, email and address first if you can.
            We do not keep the file. We delete the details we read from it after about an hour.</p>
          <label className="mt-2 flex min-h-11 items-start gap-3 py-1">
            <input type="checkbox" checked={consent} disabled={!live || busy} onChange={(event) => setConsent(event.target.checked)} className="mt-0.5 size-5 shrink-0 accent-brand" />
            <span>I agree to send my resume and the job requirements to Sarvam.</span>
          </label>
        </div>
        {error}
        <button type="submit" disabled={!ready || busy} className={`mt-4 ${primary}`}>
          {busy ? <><Icon name="spinner" />Sending…</> : "Read my resume"}
        </button>
        {!live && <p className="mt-3 text-sm text-muted">Uploads are turned off right now. You can still look at the sample.</p>}
      </form>

      <section aria-label="Sample" className="self-start rounded-xl bg-stage p-5 text-white lg:col-span-5">
        <h2 className={heading}>No resume to hand?</h2>
        <p className="mt-2">Try a made-up support specialist applying for a customer success job. The match is a prepared example, so nothing is uploaded.</p>
        <button type="button" disabled={busy} onClick={onSample} className={`mt-4 ${secondary}`}>Use the sample resume</button>
      </section>
    </div>
  );
}

function Match({ data, live, onStage, onEdit, onRestart }: {
  data: Data; live: boolean; onStage: (stage: string) => void; onEdit?: () => void; onRestart: () => void;
}) {
  const { score, evidence } = data.match!;
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => title.current?.focus(), []);
  return (
    <div className="mt-8 space-y-6">
      <section aria-label="Resume match" className={`flex flex-wrap items-center gap-x-8 gap-y-5 ${card}`}>
        <ScoreRing score={score} />
        <div className="min-w-0 flex-1 basis-56">
          <h2 ref={title} tabIndex={-1} className="font-display text-2xl font-bold tracking-tight outline-none">Resume match for practice</h2>
          <p className="mt-1 font-medium">{data.job!.title}</p>
          <p className="mt-2 text-muted">This shows how clearly your resume covers the job requirements. It is an AI estimate, not a hiring decision.
            The AI is told to leave out your name, age, gender, photo and address.</p>
          {!onEdit && <p className="mt-2 font-medium">Sample: a made-up resume with a prepared result.</p>}
        </div>
        <div className="flex flex-wrap gap-3">
          {onEdit && <button type="button" onClick={onEdit} className={secondary}>Edit details</button>}
          <button type="button" onClick={onRestart} className={secondary}>{onEdit ? "Start over" : "Use my own resume"}</button>
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-12">
        <section aria-label="Job requirements" className="min-w-0 lg:col-span-7">
          <h2 className={heading}>Job requirements</h2>
          <p className="mt-1 text-sm text-muted">Must-haves count double. Partly shown earns half.</p>
          <ul className="mt-4 space-y-3">
            {evidence.map(({ requirement, result, quote }, index) => {
              const { label, icon, colour } = RESULTS[result];
              return (
                <li key={index} className={card}>
                  <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
                    <h3 className="min-w-0 flex-1 basis-60 font-semibold break-words">{requirement.text}</h3>
                    <p className={`flex items-center gap-2 font-semibold ${colour}`}><Icon name={icon} />{label}</p>
                  </div>
                  <p className="text-sm text-muted">{requirement.must_have ? "Must have" : "Nice to have"}</p>
                  {quote && <blockquote className="mt-3 rounded-lg bg-well px-4 py-3 break-words">“{quote}”</blockquote>}
                  {result === "missing" && <p className="mt-3">If you have done this, add it to your resume. If not, prepare an honest answer about it.</p>}
                </li>
              );
            })}
          </ul>
        </section>

        <section aria-label="Interview stages" className="min-w-0 lg:col-span-5">
          <h2 className={heading}>Choose an interview stage</h2>
          <p className="mt-1 text-sm text-muted">Each has five questions, with follow-ups based on your answers.</p>
          <ul className="mt-4 space-y-3">
            {data.stages.map(({ id, label, covers }) => (
              <li key={id} className={card}>
                <h3 className="font-display text-lg font-semibold">{label}</h3>
                <ul className="mt-2 list-disc space-y-1 pl-5">{covers.map((item) => <li key={item}>{item}</li>)}</ul>
                <button type="button" disabled={!live} onClick={() => onStage(id)} className={`mt-4 ${primary}`}>
                  {!live && <Icon name="lock" />}Start {label}
                </button>
              </li>
            ))}
          </ul>
          {!live && <p className="mt-3 text-sm text-muted">Live conversation is turned off right now.</p>}
        </section>
      </div>
    </div>
  );
}
