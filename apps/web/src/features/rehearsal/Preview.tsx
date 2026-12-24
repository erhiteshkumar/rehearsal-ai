"use client";

import { useEffect, useState } from "react";
import scenario from "../../../../../scenarios/customer-support/delayed-order.json";

const { turns, title } = scenario;

export default function Preview() {
  const [index, setIndex] = useState(0);
  const [ready, setReady] = useState(false);
  useEffect(() => setReady(true), []);
  const turn = turns[index];
  return (
    <main className="mx-auto max-w-3xl px-6 pb-14">
      <header className="flex items-center justify-between border-b border-stone-300 py-6">
        <strong className="text-xl tracking-tight">Rehearsal AI</strong>
        <span className="font-mono text-xs">Scripted preview</span>
      </header>
      <section className="pt-14 sm:pt-20">
        <p className="text-sm font-semibold text-teal-800">Customer support / Hindi + Hinglish</p>
        <h1 className="mt-3 text-4xl font-semibold tracking-tight sm:text-5xl">{title}</h1>
        <p className="mt-3 text-stone-600">Help a customer whose delivery was due yesterday.</p>
        <div aria-live="polite" aria-atomic="true" className="mt-8">
          <div className="rounded-2xl bg-teal-950 p-7 text-white">
            <div className="flex justify-between text-sm text-teal-100">
              <span>Customer · {turn.mood}</span>
              <span>{index + 1} / {turns.length}</span>
            </div>
            <blockquote lang="hi-Latn" className="mt-5 text-2xl leading-snug">“{turn.message}”</blockquote>
          </div>
          <p className="mt-7 font-semibold">{turn.reply ? "Your goal" : "What worked"}</p>
          <p className="mt-1 text-stone-700">{turn.hint}</p>
          {turn.reply && <p lang="hi-Latn" className="mt-5 border-l-2 border-teal-600 pl-4">{turn.reply}</p>}
        </div>
        <button disabled={!ready} className="disabled:opacity-60 mt-7 cursor-pointer rounded-lg bg-teal-800 px-5 py-3 font-semibold text-white hover:bg-teal-900 focus-visible:outline-2 focus-visible:outline-offset-4"
          onClick={() => setIndex((current) => (current + 1) % turns.length)}>
          {turn.reply ? "Use sample reply →" : "Restart scenario"}
        </button>
      </section>
    </main>
  );
}
