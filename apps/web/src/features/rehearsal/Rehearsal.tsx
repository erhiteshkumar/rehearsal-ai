"use client";

import { useEffect, useState } from "react";
import scenario from "../../../../../scenarios/customer-support/delayed-order.json";
import logo from "../../app/icon.svg";
import Interview from "./Interview";
import { limitFrom, limitMessage, type Limit } from "./limits";
import Live, { HINDI, languageOptions, LANGUAGES, LimitNotice, supportKey, TURNS_URL, type Language } from "./Live";
import Preview from "./Preview";
import Select from "./Select";
import VoiceLab from "./VoiceLab";
import { card, Icon, primary, secondary, Title } from "./ui";

const MODES = ["preview", "quick", "live", "interview", "voicelab"] as const;
type Mode = (typeof MODES)[number];
type Availability = { live: boolean; samples: number; languages?: Language[]; limit?: Limit };

const UNAVAILABLE: Availability = { live: false, samples: 0 };

/** The open section and its language are kept in the address, such as `/#live/ta-IN`, so Back, Forward, refresh and shared links work. */
function readAddress() {
  const [section, code] = window.location.hash.slice(1).split("/");
  return {
    mode: MODES.find((id) => id === section) ?? "preview",
    language: LANGUAGES.find((id) => id === code) ?? HINDI,
  };
}
/** Languages with a Quick-Test but no conversation yet. */
const QUICK_ONLY: Language[] = ["ml-IN", "od-IN", "mr-IN"];
const CONVERSATIONS = LANGUAGES.filter((code) => !QUICK_ONLY.includes(code));
const hasLanguages = (mode: Mode) => mode === "quick" || mode === "live";
const addressOf = (mode: Mode, language: Language) =>
  mode === "preview" ? window.location.pathname : `#${mode}${hasLanguages(mode) && language !== HINDI ? `/${language}` : ""}`;

export default function Rehearsal() {
  const [mode, setMode] = useState<Mode>("preview");
  const [chosen, setChosen] = useState<Language>(HINDI);
  // null while checking. The scripted preview never depends on the answer.
  const [available, setAvailable] = useState<Availability | null>(null);

  // The Quick-Test needs recordings in the language. A conversation does not.
  const offeredIn = (section: Mode) => (section === "quick" ? available?.languages ?? [HINDI] : CONVERSATIONS);
  const languageIn = (section: Mode) => (offeredIn(section).includes(chosen) ? chosen : HINDI);
  const language = languageIn(mode);

  // Only a click starts paid replies. A refresh, a link or the Back button must not.
  const [started, setStarted] = useState(false);

  function open(next: Mode) {
    if (next !== mode) window.history.pushState(null, "", addressOf(next, languageIn(next)));
    setMode(next);
    setStarted(true);
  }

  function choose(next: Language) {
    window.history.replaceState(null, "", addressOf(mode, next));
    setChosen(next);
  }

  useEffect(() => {
    const follow = () => {
      const address = readAddress();
      setMode(address.mode);
      if (hasLanguages(address.mode)) setChosen(address.language);
      setStarted(false);
    };
    follow();
    window.addEventListener("popstate", follow);
    return () => window.removeEventListener("popstate", follow);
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

  function practice(section: "quick" | "live") {
    const quick = section === "quick";
    const onPreview = () => open("preview");
    if (!available) {
      return <p className={`mt-8 flex max-w-3xl items-center gap-3 ${card}`}><Icon name="spinner" className="text-brand" />Checking live practice…</p>;
    }
    // A conversation that is already open in this tab can always be resumed.
    const resumes = !quick && sessionStorage.getItem(supportKey(language)) !== null;
    if (!started && !resumes) {
      if (!available.live) return <LimitNotice limit={available.limit ?? {}} onPreview={onPreview} />;
      if (quick && !available.samples) return null; // The note above explains why.
      return (
        <div className={`mt-8 max-w-3xl ${card}`}>
          <p>{quick
            ? "Two recorded agent replies play through the real pipeline, with sound. It takes about half a minute."
            : "Rohan speaks first. Then reply by voice or by typing."}</p>
          <button type="button" onClick={() => setStarted(true)} className={`mt-4 ${primary}`}>{quick ? "Start Quick-Test" : "Start conversation"}</button>
        </div>
      );
    }
    return (
      <Live key={`${section}-${language}`} language={language} samples={quick ? available.samples : 0} onPreview={onPreview} />
    );
  }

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
              <button key={id} type="button" disabled={disabled} aria-pressed={mode === id} onClick={() => open(id)}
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
            <VoiceLab />
          ) : mode === "interview" ? (
            <>
              <Title eyebrow="Job interview / English" title="Resume interview">Add your resume and a job you want, then practise the interview out loud.</Title>
              <Interview live={available?.live ?? false} onPreview={() => open("preview")} />
            </>
          ) : (
            <>
              <Title title={scenario.title} eyebrow={hasLanguages(mode) ? (
                <div className="relative flex flex-wrap items-center gap-x-2 gap-y-2">
                  <span>Customer support /</span>
                  <Select label={mode === "quick" ? "Quick-Test language" : "Conversation language"} value={language} onChange={choose}
                    options={languageOptions(offeredIn(mode))} />
                </div>
              ) : "Customer support / Hindi + Hinglish"}>Help a customer whose delivery was due yesterday.</Title>
              {mode === "preview" ? <Preview /> : practice(mode)}
            </>
          )}
        </section>
      </main>
    </>
  );
}
