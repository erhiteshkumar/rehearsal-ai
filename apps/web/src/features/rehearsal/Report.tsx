import { useEffect, useRef } from "react";
import { MoodBadge, type MoodNames } from "./Mood";
import { card, Icon, primary, ScoreRing, secondary } from "./ui";

export type Line = { speaker: "customer" | "agent"; text: string };
type Quote = { reply: number; text: string };
type Criterion = {
  id: string;
  label: string;
  points: number;
  checks: { id: string; label: string; met: boolean }[];
  quotes: Quote[];
};

type Moment = { reply: number; text: string; previous: string; mood: string; reason: string; missing: string[] };

export type ReportData = {
  score: number;
  points: number;
  max_points: number;
  criteria: Criterion[];
  improvement: { original: Quote; text: string; adds: string[] } | null;
  drill: string;
  not_mentioned?: string[];
  moments?: Moment[]; // Missing from reports saved before this was added.
};

type Props = {
  report: ReportData; mood: string; moodNames: MoodNames; customer: string; history: Line[]; reasons: Record<string, string>;
  onRestart: () => void; onLeave?: () => void;
  guided?: boolean; // The suggestion is the learner's own words plus blanks, not an AI rewrite.
};

/** A weak reply can also lower the mood. Rudeness already explains its own drop. */
export const lostPatience = (change: { reason: string; mood: string; previous?: string; previous_mood?: string }) =>
  !["improved", "worsened"].includes(change.reason) && change.mood !== (change.previous ?? change.previous_mood);

const heading = "font-display text-xl font-semibold";

/** Coaching for a finished conversation. Every quote is the learner's own words. */
export default function Report({ report, mood, moodNames, customer, history, reasons, onRestart, onLeave, guided }: Props) {
  const { score, points, max_points: total, criteria, improvement, drill, not_mentioned: gaps = [], moments = [] } = report;
  const setbacks = moments.filter((moment) => moment.reason !== "improved");
  const replies = history.filter((line) => line.speaker === "agent").length;
  const title = useRef<HTMLHeadingElement>(null);
  // The report replaces the conversation, so move keyboard and screen reader users to its start.
  useEffect(() => title.current?.focus(), []);

  return (
    <div className="mt-6 space-y-6">
      <section aria-label="Score" className={`flex flex-wrap items-center gap-x-8 gap-y-5 ${card}`}>
        <ScoreRing score={score} />
        <div className="min-w-0 flex-1 basis-56">
          <h2 ref={title} tabIndex={-1} className="font-display text-2xl font-bold tracking-tight outline-none">Your coaching report</h2>
          <p className="mt-2">{points} of {total} points from {replies} {replies === 1 ? "reply" : "replies"}</p>
          <p className="mt-3">{customer} ended <MoodBadge mood={mood} names={moodNames} /></p>
        </div>
        <div className="flex flex-wrap gap-3">
          <button type="button" onClick={onRestart} className={primary}>Start again</button>
          {onLeave && <button type="button" onClick={onLeave} className={secondary}>Choose another stage</button>}
        </div>
      </section>

      {moments.length > 0 && (
        <section aria-label="What went wrong" className={card}>
          <h2 className={heading}>What went wrong</h2>
          {setbacks.length === 0 ? (
            <p className="mt-3">Nothing. Every reply helped{mood === "Relieved" ? "." : `, but the conversation ended before ${customer} was fully satisfied.`}</p>
          ) : (
            <ol className="mt-4 space-y-4">
              {setbacks.map((moment) => (
                <li key={moment.reply} className="border-t border-line pt-4 first:border-0 first:pt-0">
                  <p className="text-sm text-muted">Reply {moment.reply}</p>
                  <blockquote className="mt-1 rounded-lg bg-well px-4 py-3 break-words">“{moment.text}”</blockquote>
                  <p className="mt-3">{reasons[moment.reason]}{lostPatience(moment) && ` ${customer} lost patience.`}</p>
                  {moment.missing.length > 0 && <p className="mt-1 font-medium">Still missing: {moment.missing.join(", ")}</p>}
                  <p className="mt-3 flex flex-wrap items-center gap-2 text-sm">
                    {moment.mood === moment.previous ? <>{customer} stayed <MoodBadge mood={moment.mood} names={moodNames} /></>
                      : <>{customer} went from <MoodBadge mood={moment.previous} names={moodNames} /> to <MoodBadge mood={moment.mood} names={moodNames} /></>}
                  </p>
                </li>
              ))}
            </ol>
          )}
        </section>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <section aria-label="How you did" className="min-w-0 lg:col-span-7">
          <h2 className={heading}>How you did</h2>
          <p className="mt-1 text-sm text-muted">Sarvam Prism checked every reply. Each tick is worth {total / criteria.length / 2} points.</p>
          <ol className="mt-4 space-y-4">
            {criteria.map((criterion) => <Result key={criterion.id} criterion={criterion} most={total / criteria.length} />)}
          </ol>
        </section>

        <div className="min-w-0 space-y-6 lg:col-span-5">
          <section aria-label="One improved reply" className={card}>
            <h2 className={heading}>One improved reply</h2>
            {improvement ? (
              <>
                <p className="mt-4 text-sm text-muted">What you said in reply {improvement.original.reply}</p>
                <blockquote className="mt-1 rounded-lg border border-line bg-well p-4 break-words">{improvement.original.text}</blockquote>
                <p className="mt-4 text-sm font-semibold text-brand">
                  {guided ? "Your reply, with blanks to fill in"
                    : `${improvement.adds.length > 0 ? "Stronger reply" : "Another way to say it"}, written by AI`}
                </p>
                <p className="mt-1 rounded-lg border border-relieved/30 bg-relieved-wash p-4 break-words">{improvement.text}</p>
                {guided && <p className="mt-2 font-medium">Fill in the blanks with what really happened.</p>}
                {improvement.adds.length > 0 ? (
                  <>
                    <p className="mt-4 text-sm text-muted">{guided ? "What the blanks add" : "What it puts right"}</p>
                    <ul className="mt-1 space-y-1">{improvement.adds.map((label) => <Tick key={label} met>{label}</Tick>)}</ul>
                  </>
                ) : <p className="mt-4 text-sm text-muted">You missed nothing, so there is nothing to put right.</p>}
              </>
            ) : (
              <p className="mt-3">
                {guided ? "There is nothing to add to a reply this time." : "No suggestion is available this time. Your scores are not affected."}
              </p>
            )}
          </section>

          {gaps.length > 0 && (
            <section aria-label="Job requirements you did not mention" className={card}>
              <h2 className={heading}>Job requirements you did not mention</h2>
              <ul className="mt-3 list-disc space-y-1 pl-5">{gaps.map((gap) => <li key={gap}>{gap}</li>)}</ul>
              <p className="mt-3 text-sm text-muted">One interview cannot cover everything. Have a real example ready for each.</p>
            </section>
          )}

          <section aria-label="Next exercise" className="rounded-xl bg-stage p-5 text-white">
            <h2 className={heading}>Next exercise</h2>
            <p className="mt-2">{drill}</p>
          </section>

          <details className={card}>
            <summary className="min-h-11 cursor-pointer content-center font-semibold">Full conversation</summary>
            <ol className="mt-3 space-y-3">
              {history.map((line, index) => (
                <li key={index}>
                  <span className="text-sm font-semibold text-brand">{line.speaker === "customer" ? customer : "You"}</span>
                  <p className="break-words">{line.text}</p>
                </li>
              ))}
            </ol>
          </details>
        </div>
      </div>

      <p className="text-sm text-muted">Scores come only from the words in your replies. They are AI estimates and do not
        measure feelings or pronunciation.</p>
    </div>
  );
}

function Result({ criterion: { label, points, checks, quotes }, most }: { criterion: Criterion; most: number }) {
  return (
    <li className={card}>
      <div className="flex items-baseline justify-between gap-3">
        <h3 className="font-display text-lg font-semibold">{label}</h3>
        <p className="font-semibold whitespace-nowrap tabular-nums">{points} / {most}</p>
      </div>
      <div aria-hidden="true" className="mt-2 h-2 overflow-hidden rounded-full bg-stone-200">
        <div className="h-full bg-brand" style={{ width: `${(points / most) * 100}%` }} />
      </div>
      <ul className="mt-3 space-y-1">{checks.map((check) => <Tick key={check.id} met={check.met}>{check.label}</Tick>)}</ul>
      {quotes.map((quote) => (
        <blockquote key={quote.reply} className="mt-3 rounded-lg bg-well px-4 py-3 break-words">
          “{quote.text}” <span className="text-sm whitespace-nowrap text-muted">Reply {quote.reply}</span>
        </blockquote>
      ))}
    </li>
  );
}

function Tick({ met, children }: { met: boolean; children: string }) {
  return (
    <li className={`flex items-start gap-2 ${met ? "" : "text-frustrated"}`}>
      <Icon name={met ? "check" : "level"} className={`mt-0.5 ${met ? "text-relieved" : ""}`} />
      <span>{!met && <span className="font-semibold">Missed: </span>}{children}</span>
    </li>
  );
}
