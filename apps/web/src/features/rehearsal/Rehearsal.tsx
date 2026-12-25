"use client";

import { useEffect, useState } from "react";
import scenario from "../../../../../scenarios/customer-support/delayed-order.json";
import Live, { TURNS_URL } from "./Live";
import Preview from "./Preview";

type Mode = "preview" | "quick" | "live";
type Availability = { live: boolean; samples: number };

const UNAVAILABLE: Availability = { live: false, samples: 0 };

export default function Rehearsal() {
  const [mode, setMode] = useState<Mode>("preview");
  // null while checking. The scripted preview never depends on the answer.
  const [available, setAvailable] = useState<Availability | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetch(TURNS_URL, { signal: controller.signal })
      .then((response) => (response.ok ? response.json() : { available: false, samples: 0 }))
      .then((data) => setAvailable({ live: data.available === true, samples: Number(data.samples) || 0 }))
      .catch(() => {
        if (!controller.signal.aborted) setAvailable(UNAVAILABLE);
      });
    return () => controller.abort();
  }, []);

  const modes: { id: Mode; label: string; disabled: boolean }[] = [
    { id: "preview", label: "Scripted preview", disabled: false },
    { id: "quick", label: "Judge Quick-Test", disabled: !available?.live || !available.samples },
    { id: "live", label: "Live conversation", disabled: !available?.live },
  ];

  return (
    <main className="mx-auto max-w-3xl px-6 pb-14">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-stone-300 py-6">
        <strong className="text-xl tracking-tight">Rehearsal AI</strong>
        <div role="group" aria-label="Mode" className="flex flex-wrap rounded-lg border border-stone-300 p-1 text-sm">
          {modes.map(({ id, label, disabled }) => (
            <button key={id} type="button" disabled={disabled} aria-pressed={mode === id} onClick={() => setMode(id)}
              className="cursor-pointer rounded-md px-3 py-1.5 font-semibold aria-pressed:bg-teal-800 aria-pressed:text-white disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2">
              {label}
            </button>
          ))}
        </div>
      </header>
      {available && !available.live && (
        <p className="mt-3 text-right text-sm text-stone-600">Live conversation is turned off right now.</p>
      )}
      {available?.live && !available.samples && (
        <p className="mt-3 text-right text-sm text-stone-600">Judge Quick-Test needs its sample recordings.</p>
      )}
      <section className="pt-14 sm:pt-20">
        <p className="text-sm font-semibold text-teal-800">Customer support / Hindi + Hinglish</p>
        <h1 className="mt-3 text-4xl font-semibold tracking-tight sm:text-5xl">{scenario.title}</h1>
        <p className="mt-3 text-stone-600">Help a customer whose delivery was due yesterday.</p>
        {mode === "preview" ? <Preview /> : <Live key={mode} samples={mode === "quick" ? available?.samples : 0} />}
      </section>
    </main>
  );
}
