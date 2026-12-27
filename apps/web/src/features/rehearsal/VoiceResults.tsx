import { card, Icon } from "./ui";

type Voice = {
  label: string; attempts: number; clips: number; details_kept: number; details: number;
  word_error: number; character_error: number; median_ms: number; slowest_ms: number;
};
type Case = { id: string; text: string; details: string[]; results: Record<string, { transcript: string; changed: string[] }> };
export type Round = { id: "plain" | "mood"; made: string; voices: Voice[]; cases: Case[]; votes: Record<string, number> | null };

const percent = (value: number) => `${(value * 100).toFixed(1)}%`;
const seconds = (ms: number) => `${(ms / 1000).toFixed(1)} s`;

const ROWS: [string, (voice: Voice) => string][] = [
  ["Amounts, IDs and dates kept", (voice) => `${voice.details_kept} of ${voice.details}`],
  ["Words changed", (voice) => percent(voice.word_error)],
  ["Characters changed", (voice) => percent(voice.character_error)],
  ["Usual time to make a clip", (voice) => seconds(voice.median_ms)],
  ["Slowest clip", (voice) => seconds(voice.slowest_ms)],
  ["Clips made, out of attempts", (voice) => `${voice.clips} of ${voice.attempts}`],
];

/** What Saaras heard in each saved clip, plus the votes so far. */
export default function VoiceResults({ rounds, language }: { rounds: Round[]; language: string }) {
  return (
    <section aria-label="Results">
      <h2 className="font-display text-2xl font-semibold">Results</h2>
      <p className="mt-1 text-muted">Saaras wrote down what it heard in every clip. We compared that with the original line.</p>
      <div className="mt-6 space-y-10">{rounds.map((round) => <RoundResults key={round.id} round={round} language={language} />)}</div>
      <p className="mt-4 text-sm text-muted">One speaker and one clip per line. A difference can come from the voice or from Saaras, so listen before
        blaming the voice. This small test does not prove one voice is better.</p>
    </section>
  );
}

const ABOUT = {
  plain: ["Default settings", "Both voices read the lines without any mood controls."],
  mood: ["With mood controls", "Each voice used its own most expressive setting, so the settings are not identical."],
};
const CHOICES: Record<string, string> = { Tie: "No preference", Neither: "Neither did" };

function RoundResults({ round, language }: { round: Round; language: string }) {
  const { votes } = round;
  const [title, about] = ABOUT[round.id];
  const total = Object.values(votes ?? {}).reduce((sum, count) => sum + count, 0);
  return (
    <section aria-label={title}>
      <h3 className="font-display text-xl font-semibold">{title}</h3>
      <p className="mt-1 text-muted">{about} Recorded {round.made}.</p>
      <div className={`mt-4 ${card}`}>
        <table className="w-full text-left tabular-nums">
          <thead>
            <tr className="border-b border-line">
              <th scope="col" className="py-2 pr-2"><span className="sr-only">Measure</span></th>
              {round.voices.map((voice) => <th key={voice.label} scope="col" className="px-2 py-2 font-display text-lg">{voice.label}</th>)}
            </tr>
          </thead>
          <tbody>
            {ROWS.map(([label, show]) => (
              <tr key={label} className="border-b border-line last:border-0">
                <th scope="row" className="py-3 pr-2 font-normal text-muted">{label}</th>
                {round.voices.map((voice) => <td key={voice.label} className="px-2 py-3 font-semibold">{show(voice)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className={`mt-4 ${card}`}>
        <h4 className="font-display text-lg font-semibold">Blind votes</h4>
        {!votes ? <p className="mt-2 text-muted">Hidden until you finish the mood pairs, so your votes stay blind.</p> : total ? (
          <dl className="mt-3 grid grid-cols-2 gap-3 tabular-nums sm:grid-cols-4">
            {Object.entries(votes).map(([choice, count]) => (
              <div key={choice}>
                <dt className="text-sm text-muted">{round.id === "mood" && choice === "Tie" ? "Both equally" : CHOICES[choice] ?? choice}</dt>
                <dd className="text-xl font-semibold">{count}</dd>
              </div>
            ))}
          </dl>
        ) : <p className="mt-2 text-muted">No votes yet.</p>}
      </div>

      <details className={`mt-4 ${card}`}>
        <summary className="min-h-11 cursor-pointer content-center font-semibold">What Saaras heard, line by line</summary>
        <ol className="mt-3 space-y-5">
          {round.cases.map((item) => (
            <li key={item.id} className="border-t border-line pt-4">
              <p className="text-sm text-muted">Original line</p>
              <p lang={language} className="break-words">{item.text}</p>
              <dl className="mt-3 space-y-3">
                {round.voices.map(({ label }) => {
                  const result = item.results[label];
                  return (
                    <div key={label} className="rounded-lg bg-well px-4 py-3">
                      <dt className="text-sm font-semibold">{label}</dt>
                      <dd lang={language} className="break-words">{result ? result.transcript : "No clip"}</dd>
                      {result?.changed.length ? (
                        <dd className="mt-1 flex items-start gap-2 text-sm font-medium text-frustrated">
                          <Icon name="alert" />Not heard as written: {result.changed.join(", ")}
                        </dd>
                      ) : null}
                    </div>
                  );
                })}
              </dl>
            </li>
          ))}
        </ol>
      </details>
    </section>
  );
}
