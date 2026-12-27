import { useEffect, useRef, useState } from "react";
import languages from "../../../../../scenarios/customer-support/languages/delayed-order.json";
import scenario from "../../../../../scenarios/customer-support/delayed-order.json";
import { HINDI, type Language } from "./Live";
import { MoodBadge } from "./Mood";
import Select from "./Select";
import VoiceResults, { type Round } from "./VoiceResults";
import { card, ErrorMessage, Icon, primary, secondary, Title } from "./ui";

const URL_BASE = "/api/voicelab";
const SIDES = ["a", "b"] as const;

type Side = (typeof SIDES)[number];
type Ballot = { choice: Side | "tie" | "neither"; a: string | null; b: string | null };
type Pair = { id: string; round: "plain" | "mood"; intent: string; text: string; vote: Ballot | null };
type Lab = { language: Language; languages: Language[]; votes_until_reveal: number; rounds: Round[]; pairs: Pair[] };

/** A shared link can name the language, such as `/#voicelab/ta-IN`. */
const languageInAddress = () => (window.location.hash.split("/")[1] || HINDI) as Language;

/** Compare two saved voices without knowing which is which. Never uses live credits. */
export default function VoiceLab() {
  const [language, setLanguage] = useState(languageInAddress);
  const [available, setAvailable] = useState<Language[]>([]);

  useEffect(() => {
    const follow = () => setLanguage(languageInAddress());
    window.addEventListener("popstate", follow);
    return () => window.removeEventListener("popstate", follow);
  }, []);

  function choose(next: Language) {
    window.history.replaceState(null, "", next === HINDI ? "#voicelab" : `#voicelab/${next}`);
    setLanguage(next);
  }

  return (
    <>
      <Title title="VoiceLab" eyebrow={available.length > 1 ? (
        <div className="relative flex flex-wrap items-center gap-x-2 gap-y-2">
          <span>Voice comparison /</span>
          <Select label="VoiceLab language" value={available.includes(language) ? language : available[0]} onChange={choose}
            options={available.map((code) => ({ value: code, label: code === HINDI ? "Hindi + Hinglish" : languages[code].label }))} />
        </div>
      ) : "Voice comparison / Hindi + Hinglish"}>Hear the same line in two hidden voices, then find out which was which.</Title>
      <Comparison key={language} language={language} onLanguages={setAvailable} />
    </>
  );
}

function Comparison({ language, onLanguages }: { language: Language; onLanguages: (languages: Language[]) => void }) {
  const [lab, setLab] = useState<Lab | null>(null);
  const [index, setIndex] = useState(0);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setError("");
    fetch(`${URL_BASE}?language=${encodeURIComponent(language)}`, { signal: controller.signal, cache: "no-store" })
      .then((response) => (response.ok ? response.json() : Promise.reject()))
      .then((data: Lab) => {
        setLab(data);
        onLanguages(data.languages);
        setIndex(Math.max(data.pairs.findIndex((pair) => !pair.vote), 0));
      })
      .catch(() => { if (!controller.signal.aborted) setError("VoiceLab could not be loaded."); });
    return () => controller.abort();
  }, [attempt]);

  if (error) return (
    <div className={`mt-8 max-w-3xl ${card}`}>
      <ErrorMessage>{error}</ErrorMessage>
      <button type="button" onClick={() => setAttempt(attempt + 1)} className={`mt-4 ${primary}`}>Try again</button>
    </div>
  );
  if (!lab) return (
    <p className={`mt-8 flex max-w-3xl items-center gap-3 ${card}`}><Icon name="spinner" className="text-brand" />Opening VoiceLab…</p>
  );
  if (!lab.pairs.length) return (
    <div className={`mt-8 max-w-3xl ${card}`}>
      <h2 className="font-display text-xl font-semibold">No recordings yet</h2>
      <p className="mt-2">The comparison appears here once both voices have been recorded.</p>
    </div>
  );

  const { pairs, rounds, votes_until_reveal: left } = lab;
  const pair = pairs[index];
  return (
    <div className="mt-6 space-y-8">
      <BlindTest key={pair.id} language={lab.language} pair={pair} number={index + 1} total={pairs.length} left={left} onVote={setLab}
        onNext={() => setIndex((index + 1) % pairs.length)} />
      {!left && <YourChoices pairs={pairs.filter((item) => item.round === "mood")} />}
      <VoiceResults rounds={rounds} language={lab.language} />
    </div>
  );
}

type TestProps = { language: Language; pair: Pair; number: number; total: number; left: number; onVote: (lab: Lab) => void; onNext: () => void };

/** Shown once the mood round is finished, because the names stay hidden until then. */
function YourChoices({ pairs }: { pairs: Pair[] }) {
  if (!pairs.length) return null;
  const count = (test: (vote: Ballot) => boolean) => pairs.filter(({ vote }) => vote && test(vote)).length;
  const picked = (name: string) => count((vote) => (vote.choice === "a" || vote.choice === "b") && vote[vote.choice] === name);
  return (
    <section aria-label="Your choices" className={card}>
      <h2 className="font-display text-xl font-semibold">The names are out</h2>
      <p className="mt-2">Across the {pairs.length} mood pairs, you chose Flash {picked("Flash")}, Beta {picked("Beta")}, both equally{" "}
        {count((vote) => vote.choice === "tie")} and neither {count((vote) => vote.choice === "neither")}.</p>
    </section>
  );
}

function BlindTest({ language, pair, number, total, left, onVote, onNext }: TestProps) {
  const [clips, setClips] = useState<Record<Side, string> | null>(null);
  const [heard, setHeard] = useState<Record<Side, boolean>>({ a: false, b: false });
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const players = useRef<Partial<Record<Side, HTMLAudioElement | null>>>({});
  const { vote } = pair;

  useEffect(() => {
    const controller = new AbortController();
    const urls: string[] = [];
    setError("");
    Promise.all(SIDES.map(async (side) => {
      const response = await fetch(`${URL_BASE}/clips/${pair.id}/${side}`, { signal: controller.signal });
      if (!response.ok) throw new Error((await response.json().catch(() => null))?.detail);
      const url = URL.createObjectURL(await response.blob());
      urls.push(url);
      return url;
    })).then(([a, b]) => { if (!controller.signal.aborted) setClips({ a, b }); })
      .catch((cause) => { if (!controller.signal.aborted) setError(cause?.message || "The clips could not be loaded."); });
    return () => {
      controller.abort();
      urls.forEach((url) => URL.revokeObjectURL(url));
    };
  }, [pair.id, attempt]);

  function started(side: Side) {
    players.current[side === "a" ? "b" : "a"]?.pause();
    setHeard((current) => ({ ...current, [side]: true }));
  }

  async function choose(choice: Side | "tie" | "neither") {
    setSending(true);
    setError("");
    try {
      const response = await fetch(`${URL_BASE}/votes`, {
        method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ pair: pair.id, choice }),
      });
      const data = await response.json().catch(() => null);
      if (!response.ok || !data) throw new Error(typeof data?.detail === "string" ? data.detail : "");
      onVote(data);
    } catch (cause) {
      setError((cause instanceof Error && !(cause instanceof TypeError) && cause.message) || "Your vote was not saved. Try again.");
    } finally {
      setSending(false);
    }
  }

  const mood = pair.round === "mood";
  const tie = mood ? "Both equally" : "No preference";
  const ready = heard.a && heard.b && !sending;
  return (
    <section aria-label="Blind comparison">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 className="font-display text-xl font-semibold">
          {mood ? `Which voice sounds more ${pair.intent.toLowerCase()}?` : "Which voice do you prefer?"}
        </h2>
        <p className="text-sm text-muted">Pair {number} of {total}</p>
      </div>
      <div className={`mt-4 ${card}`}>
        <p>Meant to sound <MoodBadge names={scenario.playbook.moods} mood={pair.intent} /></p>
        <p lang={language} className="mt-3 text-xl leading-relaxed break-words">{pair.text}</p>
      </div>
      {error && <ErrorMessage>{error}</ErrorMessage>}
      {error && !clips && (
        <button type="button" onClick={() => setAttempt(attempt + 1)} className={`mt-4 ${primary}`}>Load the clips again</button>
      )}
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        {SIDES.map((side) => {
          const name = `Voice ${side.toUpperCase()}`;
          const chosen = vote?.choice === side;
          return (
            <div key={side} className={`${card} ${chosen ? "border-relieved bg-relieved-wash" : ""}`}>
              <h3 className="font-display text-lg font-semibold">{name}{vote?.[side] && ` was ${vote[side]}`}</h3>
              {clips ? (
                <audio controls preload="auto" src={clips[side]} aria-label={`${name}, AI-generated`} className="mt-3 w-full"
                  ref={(element) => { players.current[side] = element; }} onPlay={() => started(side)} />
              ) : <p className="mt-3 text-muted">{error ? "Not loaded" : "Loading…"}</p>}
              {vote ? chosen && <p className="mt-3 flex items-center gap-2 font-medium text-relieved"><Icon name="check" />Your choice</p> : (
                <button type="button" disabled={!ready} onClick={() => void choose(side)} className={`mt-4 w-full ${secondary}`}>{mood ? name : `I prefer ${name}`}</button>
              )}
            </div>
          );
        })}
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-3" aria-live="polite">
        {vote ? (
          <>
            {(vote.choice === "tie" || vote.choice === "neither") && (
              <p className="font-medium">You chose: {vote.choice === "neither" ? "Neither did" : tie}</p>
            )}
            {total > 1 && <button type="button" onClick={onNext} className={primary}>Next pair</button>}
            {left > 0 && <p className="text-sm text-muted">Voice names appear after {left} more mood {left === 1 ? "pair" : "pairs"}.</p>}
          </>
        ) : (
          <>
            <button type="button" disabled={!ready} onClick={() => void choose("tie")} className={secondary}>{tie}</button>
            {mood && <button type="button" disabled={!ready} onClick={() => void choose("neither")} className={secondary}>Neither did</button>}
            {!(heard.a && heard.b) && <p className="text-sm text-muted">Play both voices to vote.</p>}
          </>
        )}
      </div>
      <p className="mt-3 text-sm text-muted">Both voices are AI-generated and set to a similar loudness. The order is random. These saved clips use no live credits.</p>
    </section>
  );
}
