# VoiceLab

VoiceLab compares Bulbul Flash with an unreleased voice, labelled only “Beta”. It asks two questions: does each voice keep the details correct, and which one fits the mood better? Take the test on the [live demo](https://rehearsal.hisabai.in/#voicelab).

## Method

- **Lines:** [16 synthetic Hindi and Hinglish lines](datasets/voicelab.json) with amounts, order IDs, dates, a code and a mood change, and [four mood lines](datasets/voicelab-languages.json) in each of seven more languages.
- **First round:** both voices read ten lines with the same speaker and default settings.
- **Mood round:** both voices read six short frustrated or relieved lines, each using its own most expressive setting.
- **Accuracy:** Saaras transcribes every clip, and the [runner](runners/voicelab.py) counts changed words and lost details.
- **Listening:** people vote without knowing which voice is which. Names and vote totals stay hidden until they finish the mood round.

## Results

**First run:** 10 Flash and 10 Beta clips, with no failed requests. Saaras heard all 13 details correctly in both voices, with no changed words. These lines were therefore too easy to separate the voices on accuracy. Emotion and naturalness need listeners’ votes, and one clip per line is too few to compare speed.

**Mood round:** 6 Flash and 6 Beta clips, with no failed requests. All 4 details survived in both voices, with no changed words.

**Listener results:** 10 listeners, one browser each, cast 42 votes by 26 December 2026. The builder’s own votes and an earlier pilot are excluded. A listener leans towards a voice if they chose it more often than the other on the four frustrated lines.

| Frustrated lines | Leaned Beta | Leaned Flash | No lean | Two-sided sign test |
| --- | --- | --- | --- | --- |
| Finished the mood round | 3 | 0 | 0 | p = 0.25 |
| Everyone who voted | 8 | 1 | 1 | p = 0.04 |

This is an early sign that Beta conveys frustration better, not proof. Only 3 of the 10 listeners finished the round, fewer than the 6 we wanted, and 4 of the 8 leans towards Beta rest on a single vote. The two relieved lines went the other way, with 4 votes for Flash and 2 for Beta from three listeners, too few to pick a winner. On the ordinary lines, two listeners gave 6 ties, 4 votes for Flash and 2 for Beta, after the voice names had been shown.

**Seven more languages, 27 December 2026:** English, Tamil, Telugu, Bengali, Gujarati, Kannada and Punjabi each have [four mood lines](datasets/voicelab-languages.json), three frustrated and one relieved. All 56 clips were made without a failed request, and Saaras heard both details correctly in every language for both voices. Each language keeps its own votes and results, separate from the Hindi votes above. Native speakers have not yet reviewed the Indian-language wording, and there are no listener results yet.

## Record the clips

The runner prints its plan without making requests. Set `VOICELAB_BETA_MODEL`, `VOICELAB_BETA_MOODS` and `VOICELAB_SPEAKER` privately, then add `--run`. A full run makes up to 176 billable requests. Add `--languages ta-IN` to record only some languages. Finished clips are kept, so running it again only fills gaps. Clips and raw results stay in ignored folders.

Add `#voicelab` to the site address to open the test directly, or `#voicelab/ta-IN` to open it in Tamil.

## Files

The two synthetic prompts under `datasets/adversarial/` are seed cases for numeral fidelity and code-switching. `datasets/voicelab.json` holds the 16 Hindi and Hinglish lines, and `datasets/voicelab-languages.json` four lines in each of seven more languages. Both are used by `runners/voicelab.py`, which writes private outputs to the ignored `results/` folder and labelled clips to the ignored `cache/` folder. Commit only approved aggregate findings under `reports/`.
