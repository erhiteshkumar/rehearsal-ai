"use client";

import { useEffect, useState } from "react";
import scenario from "../../../../../scenarios/customer-support/delayed-order.json";
import { MoodBadge } from "./Mood";
import { primary, secondary } from "./ui";

const { playbook, turns } = scenario;

export default function Preview() {
  const [index, setIndex] = useState(0);
  const [ready, setReady] = useState(false);
  useEffect(() => setReady(true), []);
  const turn = turns[index];
  return (
    <div className="max-w-3xl">
      <div aria-live="polite" aria-atomic="true" className="mt-8">
        <div className="rounded-xl bg-stage p-6 text-white sm:p-8">
          <div className="flex items-center justify-between gap-3 text-sm">
            <span>Customer · <MoodBadge mood={turn.mood} names={playbook.moods} /></span>
            <span className="text-teal-100 tabular-nums">{index + 1} / {turns.length}</span>
          </div>
          <blockquote lang="hi-Latn" className="mt-5 font-display text-2xl leading-relaxed font-semibold">“{turn.message}”</blockquote>
        </div>
        <h2 className="mt-8 font-display text-xl font-semibold">{turn.reply ? "Your goal" : "What worked"}</h2>
        <p className="mt-1 text-muted">{turn.hint}</p>
        {turn.reply && (
          <p lang="hi-Latn" className="mt-6 rounded-r-lg border border-l-4 border-line border-l-brand bg-white p-5">{turn.reply}</p>
        )}
      </div>
      <button type="button" disabled={!ready} className={`mt-6 ${turn.reply ? primary : secondary}`}
        onClick={() => setIndex((current) => (current + 1) % turns.length)}>
        {turn.reply ? "Use sample reply →" : "Restart scenario"}
      </button>
    </div>
  );
}
