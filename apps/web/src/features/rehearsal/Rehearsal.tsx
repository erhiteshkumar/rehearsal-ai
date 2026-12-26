"use client";

import { useEffect, useState, type ReactNode } from "react";
import languages from "../../../../../scenarios/customer-support/languages/delayed-order.json";
import scenario from "../../../../../scenarios/customer-support/delayed-order.json";
import logo from "../../app/icon.svg";
import Interview from "./Interview";
import { limitFrom, limitMessage, type Limit } from "./limits";
import Live, { HINDI, TURNS_URL, type Language } from "./Live";
import Preview from "./Preview";
import VoiceLab from "./VoiceLab";
import { Icon, primary, secondary } from "./ui";

type Mode = "preview" | "quick" | "live" | "interview" | "voicelab";
type Availability = { live: boolean; samples: number; languages?: Language[]; limit?: Limit };

const UNAVAILABLE: Availability = { live: false, samples: 0 };

export default function Rehearsal() {
  const [mode, setMode] = useState<Mode>("preview");
  const [language, setLanguage] = useState<Language>(HINDI);
  // null while checking. The scripted preview never depends on the answer.
  const [available, setAvailable] = useState<Availability | null>(null);

  // A shared link can open these two directly.
  useEffect(() => {
    const linked = window.location.hash.slice(1);
    if (linked === "voicelab" || linked === "interview") setMode(linked);
  }, []);

  const [checks, setChecks] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    fetch(TURNS_URL, { signal: controller.signal })
      .then((response) => (response.ok ? response.json() : { available: false, samples: 0 }))
      .then((data) => setAvailable({
        live: data.available === true, samples: Number(data.samples) || 0, languages: data.languages,
        limit: limitFrom(data.retry_after, data.used_up === true),
      }))
      .catch(() => {
        if (!controller.signal.aborted) setAvailable(UNAVAILABLE);
      });
    return () => controller.abort();
  }, [checks]);

  // Unlock live practice when the hourly limit clears, without a reload.
  const reopens = available?.limit?.reopens;
  useEffect(() => {
    if (!reopens) return;
    const timer = setTimeout(() => setChecks((count) => count + 1), Math.max(reopens.getTime() - Date.now(), 0) + 1000);
    return () => clearTimeout(timer);
  }, [reopens]);

  const modes: { id: Mode; label: string; disabled: boolean }[] = [
    { id: "preview", label: "Scripted preview", disabled: false },
    { id: "quick", label: "Judge Quick-Test", disabled: !available?.live || !available.samples },
    { id: "live", label: "Live conversation", disabled: !available?.live },
    { id: "interview", label: "Resume interview", disabled: false },
    { id: "voicelab", label: "VoiceLab", disabled: false },
  ];

  return (
    <>
      <header className="border-b border-line">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <strong className="flex items-center gap-3 font-display text-xl tracking-tight">
            <img src={logo.src} alt="" width={36} height={36} />
            Rehearsal AI
          </strong>
          <div role="group" aria-label="Mode" className="flex flex-wrap gap-2 text-sm">
            {modes.map(({ id, label, disabled }) => (
              <button key={id} type="button" disabled={disabled} aria-pressed={mode === id} onClick={() => setMode(id)}
                className={`${mode === id ? primary : secondary} px-4`}>
                {disabled && <Icon name="lock" />}
                {label}
              </button>
            ))}
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 pb-16 sm:px-6">
        {available && !available.live && (
          <p className="mt-3 text-sm text-muted sm:text-right">{limitMessage(available.limit ?? {})}</p>
        )}
        {available?.live && !available.samples && (
          <p className="mt-3 text-sm text-muted sm:text-right">Judge Quick-Test needs its sample recordings.</p>
        )}
        <section className="pt-8 sm:pt-10">
          {mode === "voicelab" ? (
            <>
              <Title eyebrow="Voice comparison / Hindi + Hinglish" title="VoiceLab">Hear the same line in two hidden voices, then find out which was which.</Title>
              <VoiceLab />
            </>
          ) : mode === "interview" ? (
            <>
              <Title eyebrow="Job interview / English" title="Resume interview">Add your resume and a job you want, then practise the interview out loud.</Title>
              <Interview live={available?.live ?? false} onPreview={() => setMode("preview")} />
            </>
          ) : (
            <>
              <Title title={scenario.title} eyebrow={mode === "quick" ? (
                <label className="flex flex-wrap items-center gap-2">
                  Customer support /
                  <select aria-label="Quick-Test language" value={language} onChange={(event) => setLanguage(event.target.value as Language)}
                    className="min-h-11 rounded-lg border border-edge bg-white px-3 text-ink">
                    {(available?.languages ?? [HINDI]).map((code) => (
                      <option key={code} value={code}>{code === HINDI ? "Hindi + Hinglish" : languages[code].label}</option>
                    ))}
                  </select>
                </label>
              ) : "Customer support / Hindi + Hinglish"}>Help a customer whose delivery was due yesterday.</Title>
              {mode === "preview" ? <Preview /> : (
                <Live key={mode === "quick" ? language : mode} language={mode === "quick" ? language : HINDI} samples={mode === "quick" ? available?.samples : 0} onPreview={() => setMode("preview")} />
              )}
            </>
          )}
        </section>
      </main>
    </>
  );
}

function Title({ eyebrow, title, children }: { eyebrow: ReactNode; title: string; children: string }) {
  return (
    <>
      <div className="text-sm font-semibold text-brand">{eyebrow}</div>
      <h1 className="mt-2 font-display text-3xl font-bold tracking-tight sm:text-4xl">{title}</h1>
      <p className="mt-2 text-muted">{children}</p>
    </>
  );
}
