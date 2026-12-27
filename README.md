# Rehearsal AI + VoiceLab

> **Practise real conversations before they happen.**

![Copyright](https://img.shields.io/badge/Copyright-All%20Rights%20Reserved-blue)

[![CI](https://github.com/erhiteshkumar/rehearsal-ai/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/erhiteshkumar/rehearsal-ai/actions/workflows/ci.yml)

**[Try the live demo](https://rehearsal.hisabai.in)** · **[Watch the 3-minute video](https://youtu.be/Rp4GjEED464)** · **[Practise an interview](https://rehearsal.hisabai.in/#interview)** · **[Open VoiceLab](https://rehearsal.hisabai.in/#voicelab)**

Rehearsal AI lets a support agent practise a difficult Hindi/Hinglish call with an AI customer who reacts to what they say, then coaches them on their replies. The same call also runs in English, Tamil, Telugu, Bengali, Gujarati, Kannada and Punjabi. Job seekers can upload a resume and practise an interview for a job they want. VoiceLab is a blind listening test that compares two AI voices reading the same lines. This is an entry for the [Sarvam AI Year-End Hackathon](https://www.sarvam.ai/year-end-hackathon).

![A finished Quick-Test: the customer has moved from frustrated to relieved after two replies](.github/images/conversation.png)

## Try it in a minute

1. Choose **Judge Quick-Test**. Two recorded agent replies play through the real pipeline, so no microphone is needed. It takes about half a minute. It starts in Hindi and Hinglish. To hear it in another of its eight languages, choose one from the menu above the title and the test starts again.
2. Watch Rohan, the customer, move from frustrated to neutral to relieved. The page shows the probabilities behind each change and the time taken by each stage.
3. Choose **See coaching report** for a score, the replies that earned it, a suggested reply and a next exercise.
4. Open **Resume interview** and choose **Use the sample resume**. See how a made-up resume matches a job, then start one of three interview stages.
5. Open **VoiceLab**, choose a language, listen to the short pairs and pick the voice that fits the mood better. The voice names appear after the mood pairs: six in Hindi and Hinglish, four in each other language.

Choose **Live conversation** to reply in your own words by voice or text, in any of the eight languages in the menu above the title. Each language keeps its own conversation, and a link such as `/#live/ta-IN` opens it in Tamil. The demo has a fixed number of live attempts. If they run out, the **Scripted preview**, the sample resume match and VoiceLab still work.

| Coaching report | Resume interview | VoiceLab |
| --- | --- | --- |
| ![Coaching report scoring 100 out of 100, with the replies that earned each point](.github/images/report.png) | ![A sample resume scoring 79 out of 100 against a job, with a quote for each requirement and three interview stages](.github/images/interview.png) | ![VoiceLab asking which of two hidden voices sounds more frustrated](.github/images/voicelab.png) |

## Verified integrations

| Product | Live check on 25 or 26 December 2026 |
| --- | --- |
| Mayura / Sarvam Translate (`mayura:v1`) | Translated an English delayed-order complaint into Hindi. |
| Bulbul Flash (`bulbul:v4-flash`) | Synthesised a Hindi order complaint as WAV audio. |
| Saaras (`saaras:v4`) | Transcribed the synthetic clip in code-mixed mode. The amount appeared as digits in one run and Hindi words in another. |
| Sarvam Prism (`sarvam-prism`) | Returned a probability for whether a sample agent reply acknowledged the delay. |
| Sarvam 105B (`sarvam-105b`) | Generated a complete Hindi customer reply preserving the synthetic order ID `RH-2048`. |
| Document AI Extract (`sarvam-vision-v1`) | Read a made-up one-page PDF resume in 11 seconds. Its jobs, skills, dates and education were all correct. |

The app itself uses Document AI, Saaras, Prism, 105B and Bulbul Flash. The support customer can also use the unreleased Beta voice. Translation has a working adapter and a live check, but no screen uses it yet.

**Quick-Test on the live site, 26 December 2026:** with Bulbul Flash, the two spoken replies took 1.6 and 1.3 seconds from upload to response, and the coaching report took 0.4 seconds. With the Beta voice later that day, the server spent 1.2 and 1.3 seconds on the two replies, including 0.8 seconds each to make the voice. The two sets were timed differently, so they do not show which voice is faster. The order ID and the 5:00 deadline were transcribed correctly both times. These are single runs, so accuracy, typical latency and costs still need benchmarking. A real microphone reply was checked on a local copy on 25 December.

**Quick-Test in seven more languages, 27 December 2026:** one full run in each language took the customer from frustrated to relieved, with the order ID and the 5:00 deadline transcribed correctly. The Tamil run was repeated on the live site with the Beta voice, where the server spent 1.6 and 1.7 seconds on the two replies. These are single runs, and native speakers have not yet reviewed the Indian-language wording.

The [live check script](scripts/smoke_test.py) keeps speech and transcripts in memory and uses a fixed agent reply for Prism and 105B. CI uses offline fixtures and requires no Sarvam credentials.

## The problem

A customer switches between Hindi and English while asking about a delayed ₹1,499 order. Can a support agent acknowledge the frustration, confirm the order ID and offer a realistic next step without promising a refund they cannot authorise?

Practising that exchange takes a partner who can react to the agent’s words. A useful simulator also needs to preserve details such as the amount and order ID as the speaker’s tone changes. **Rehearsal AI** lets learners practise the conversation. **VoiceLab** tests whether generated speech preserves those details, and asks listeners which voice fits the intended emotion.

## Hackathon track and scope

**Track: Beta Testers (Early Access).** VoiceLab compares Bulbul Flash with an unreleased voice, which is only ever labelled “Beta”. On the live site, the customer in the Judge Quick-Test and Live conversation uses the Beta voice too, so the learner can hear his mood. If Beta fails, Bulbul Flash speaks instead and the page says so. Interviews use Bulbul Flash.

**What works today:** one customer-support scenario in Hindi and Hinglish, and resume-based job interviews in English, both by voice or text with a coaching report, plus the VoiceLab comparison in eight languages. The Judge Quick-Test and Live conversation run the same support call in seven more languages: English, Tamil, Telugu, Bengali, Gujarati, Kannada and Punjabi. Interviews in Hindi are a next step.

### Resume interview

1. **Upload a resume** as a PDF, Word, PNG or JPG file of up to 5 pages and 5 MB, and paste the job requirements. Document AI reads the resume and 105B lists what the job asks for.
2. **Correct the details.** Nothing is scored until the learner has checked what was read.
3. **See the match.** Prism marks each requirement as Shown, Partly shown or Not found. Must-haves count double and Partly shown earns half. Quotes are copied from the resume details, never written by the AI.
4. **Choose a stage:** HR screening, Role skills or Hiring manager. Each has five questions, with follow-ups based on the answers.
5. **Read the report.** It scores relevance, examples, the learner's own part, results and clarity, and lists job requirements they never mentioned.

The match is an uncalibrated practice estimate, not a hiring decision. The AI is told to leave out the person's name, contact details, age, gender and photo.

**Why interviews have no AI rewrite:** in all three live tests, the rewrite added claims the candidate never made. Interview reports now keep the learner's own words and add fixed sentences with blanks, such as “As a result, [what changed].”

**Live test, 26 December 2026:** with a made-up resume on a local copy, the match took 0.9 seconds, each of two replies took 1.9 seconds, and the report took 0.8 seconds. This is a single run.

### Coaching rubric

This rubric is for the support call. Interviews use the same scoring with their own five criteria. Each criterion earns 0–4 points from two yes/no checks worth 2 points each. Prism answers all ten checks for every reply, and 60% or more counts as yes. That cut-off has not been calibrated against human scores yet. The report quotes the replies that earned or lost the points. Order IDs and rupee amounts are also compared exactly.

In the support call, Sarvam 105B then rewrites one reply. The app shows the rewrite only if it keeps the case facts, passes the rule checks and fixes something the learner missed, if there was anything to fix.

| Criterion | What the reviewer looks for |
| --- | --- |
| Acknowledgement | Recognises the inconvenience caused by the delay. |
| Clarification | Checks the order ID or asks for missing details. |
| Accuracy | Preserves the supplied facts and avoids unsupported promises. |
| Solution quality | Offers a feasible remedy within the scenario’s rules. |
| Next steps | Confirms who will act and when the customer can expect an update. |

**Score out of 100** = (sum of the five scores / 20) × 100. For example, 16 points gives 80/100. Coaching assesses observable replies only. A transcript alone cannot establish a learner’s psychological state or phoneme-level pronunciation.

## Architecture

| Component | Role |
| --- | --- |
| Browser and server API | Accept microphone, sample or text turns. Keep credentials on the server and enforce session and spending limits. |
| Document AI | Read an uploaded resume into fields the learner can correct. |
| Saaras | Transcribe spoken turns, and check generated VoiceLab clips independently. Text turns skip speech recognition. |
| Sarvam Prism | Give the probability that a reply acknowledges the problem, offers a next step, is dismissive or breaks the rules. Answer the coaching checks and compare a resume with a job. |
| Mood rules | Move the customer’s mood by at most one step per reply, using Prism’s probabilities. |
| Sarvam 105B | Write the customer’s next line from the scenario facts and mood, and suggest one reply in the report. In interviews, list the job requirements and ask the questions. |
| Bulbul Flash | Speak the customer’s line. |

## VoiceLab results

The first version uses [16 synthetic lines](benchmarks/datasets/voicelab.json) with amounts, order IDs, dates, a code and a mood change. In the first round, both voices read ten lines with the same speaker and default settings. In the mood round, they read six short frustrated or relieved lines, each using its own most expressive setting. Saaras transcribes every clip, and the [runner](benchmarks/runners/voicelab.py) counts changed words and lost details. Listeners then vote without knowing which voice is which. Names and vote totals stay hidden until they finish the mood round.

**First run:** 10 Flash and 10 Beta clips, with no failed requests. Saaras heard all 13 details correctly in both voices, with no changed words. These lines were therefore too easy to separate the voices on accuracy. Emotion and naturalness need listeners’ votes, and one clip per line is too few to compare speed.

**Mood round:** 6 Flash and 6 Beta clips, with no failed requests. All 4 details survived in both voices, with no changed words.

**Listener results:** 10 listeners, one browser each, cast 42 votes by 26 December 2026. The builder’s own votes and an earlier pilot are excluded. A listener leans towards a voice if they chose it more often than the other on the four frustrated lines.

| Frustrated lines | Leaned Beta | Leaned Flash | No lean | Two-sided sign test |
| --- | --- | --- | --- | --- |
| Finished the mood round | 3 | 0 | 0 | p = 0.25 |
| Everyone who voted | 8 | 1 | 1 | p = 0.04 |

This is an early sign that Beta conveys frustration better, not proof. Only 3 of the 10 listeners finished the round, fewer than the 6 we wanted, and 4 of the 8 leans towards Beta rest on a single vote. The two relieved lines went the other way, with 4 votes for Flash and 2 for Beta from three listeners, too few to pick a winner. On the ordinary lines, two listeners gave 6 ties, 4 votes for Flash and 2 for Beta, after the voice names had been shown.

**Seven more languages, 27 December 2026:** English, Tamil, Telugu, Bengali, Gujarati, Kannada and Punjabi each have [four mood lines](benchmarks/datasets/voicelab-languages.json), three frustrated and one relieved. All 56 clips were made without a failed request, and Saaras heard both details correctly in every language for both voices. Each language keeps its own votes and results, separate from the Hindi votes above. Native speakers have not yet reviewed the Indian-language wording, and there are no listener results yet.

The runner prints its plan without making requests. Set `VOICELAB_BETA_MODEL`, `VOICELAB_BETA_MOODS` and `VOICELAB_SPEAKER` privately, then add `--run`. A full run makes up to 176 billable requests. Add `--languages ta-IN` to record only some languages. Finished clips are kept, so running it again only fills gaps. Clips and raw results stay in ignored folders.

**Sharing:** add `#voicelab` to the address to open the blind test directly, or `#voicelab/ta-IN` to open it in Tamil. Copy `benchmarks/cache/voicelab/` to the server first, because Git ignores it. Compose mounts that folder read-only, and [docker-compose.https.yml](docker-compose.https.yml) adds HTTPS for a public domain. Live turns stay off unless you set a budget.

## Getting started

Use Node.js 22.18 or newer, npm, Python 3.12 and uv. No credentials are required for the preview.

```bash
git clone https://github.com/erhiteshkumar/rehearsal-ai.git
cd rehearsal-ai
npm ci
uv sync --locked --all-packages
npm run dev
```

Alternatively, run `docker compose up --build`. Open [localhost:3000](http://localhost:3000), select **Use sample reply** twice and restart. The [health endpoint](http://localhost:3000/api/health) checks FastAPI through Next.js. The [interactive API docs](http://localhost:3000/api/docs) include the shared scenario.

A fresh copy runs the scripted preview and the sample resume match. Live modes need a Sarvam key and budget settings, and VoiceLab needs recordings that are not in the repository. Try both on the [live demo](https://rehearsal.hisabai.in).

| Command | Purpose |
| --- | --- |
| `npm test` | Run offline adapter, contract and FastAPI tests. |
| `npm run typecheck` | Check TypeScript. |
| `npm run build` followed by `npm start` | Build the web app and start both services. |
| `npm run test:e2e` | Exercise the built app in a browser. Run `npx playwright install chromium` and `npm run build` first. |
| `npm run samples:quick-test` | List the missing Quick-Test replies. Add `-- --run` to record them with Bulbul Flash, one billable request each and up to 16 in total. |
| `npm run smoke:sarvam` | Make one optional billable translation request. Set `SARVAM_API_KEY` in `.env.local` first. |
| `npm run smoke:sarvam -- --turn` | Make four optional billable requests using Bulbul Flash, Saaras, Prism and 105B. |

Both commands read `SARVAM_API_KEY` from the shell or the root `.env.local`. Copy `.env.example` to `.env.local` if needed. An amount warning indicates an unexpected transcript format or value and requires review. The check recognises the sample amount in digits and a specific Hindi word form.

### Optional live conversations

Set the server key and all three positive budget settings in the root `.env.local` using [.env.example](.env.example). Restart the API or use `docker compose --env-file .env.local up --build`. The scripted preview stays free. Support conversations use synthetic practice data only. Entering live mode opens a server session. Sending a reply calls Prism, 105B and Bulbul. A spoken reply calls Saaras first. Bulbul also speaks the opening line. Rohan's is paid for once and reused until the API restarts. An interviewer's is made for each interview.

**Speaking:** tick the consent box, then record for up to 28 seconds. The browser converts the recording to 16 kHz mono WAV. The API checks its format, size, length and sound level before reserving any budget. Browsers allow microphone access only on HTTPS or localhost.

**Resume interview:** an upload counts as one live attempt and reserves 1.18 credits a page plus two turn reserves. The learner must agree before the file is sent. Sarvam may keep it for up to 45 days. The app never stores the file, and deletes the extracted details after about an hour. The sample match is prepared, so it makes no Sarvam calls until a stage is started.

**Judge Quick-Test:** one click opens a new session and sends two recorded agent replies through the same route. It needs live mode and both Hindi clips in `scenarios/customer-support/samples/`, named `delayed-order-1.wav` and `delayed-order-2.wav`. The language menu also offers English, Tamil, Telugu, Bengali, Gujarati, Kannada and Punjabi once their clips exist, named like `delayed-order-ta-IN-1.wav`. Their lines are in [languages/delayed-order.json](scenarios/customer-support/languages/delayed-order.json). Create missing clips with `npm run samples:quick-test -- --run` or record your own as 16-bit mono WAV. The page labels these clips as AI-generated, so change that label in `Live.tsx` if you use a human recording. Git and the Docker images exclude them, so a deployment needs them added separately once they are approved for publication. The customer speaks with Bulbul Flash unless the private Beta settings in [.env.example](.env.example) are set.

- `LIVE_TURN_LIMIT` caps total attempts. `LIVE_BUDGET_MILLICREDITS` caps cumulative local reservations and `LIVE_TURN_MILLICREDITS` reserves a fixed amount per attempt. 1,000 millicredits equal one credit. Set the reserve conservatively for the combined provider calls. It is an estimate, independent of the provider balance. An opening line reserves the same amount but does not count as an attempt. CLI smoke checks are separate.
- Reservations are atomic and include failed attempts. Neither restarts nor new sessions reset the counters. Raise both total limits deliberately to add capacity. Do not delete the database to restart the app.
- The rolling hourly defaults are 12 attempts per browser and 60 per API peer, shared across sessions. Session starts are capped at twice each rate. A session allows one outstanding turn and ends at relief or six successful replies, and an interview ends after five. Use the scripted preview when limits are reached.
- Native workers share `private/live.sqlite3` by default. Compose uses the `live-data` volume. Use a single host with a shared local database file. Separate replicas with independent storage do not share limits. See [retention and cookie settings](SECURITY.md).

Use `POST /api/sessions` to start and `GET /api/sessions/{id}` to resume with the same cookie. Send only `{"version": 0, "reply": "Sorry for the delay."}` to `POST /api/sessions/{id}/turns`, using the latest server version. On HTTP 409, reload the session before submitting again. Send a WAV recording as the body of `POST /api/sessions/{id}/turns/audio?version=0` with `Content-Type: audio/wav`. Use `POST /api/sessions/{id}/finish` to close it early, then `POST /api/sessions/{id}/report` for the coaching report.

**Coaching report:** each new report counts as one live attempt, although it calls Prism once per reply, then 105B, then Prism again. An interview report skips 105B. Allow for that in `LIVE_TURN_MILLICREDITS`. The report is saved with its session, so opening it again makes no Sarvam calls.

## Project structure

| Path | Responsibility |
| --- | --- |
| [apps/web](apps/web) | Next.js, React and Tailwind interface with same-origin API forwarding |
| [apps/api](apps/api) | FastAPI health, scenario, interview and live session routes |
| [packages](packages) | Shared Python contracts, scenario loader, Sarvam adapters, and the mood, voice and evaluation engines |
| [scenarios](scenarios) | Scripted conversations, the sample interview and JSON Schema |
| [benchmarks](benchmarks) | VoiceLab test lines and the runner that records and scores them |
| [tests](tests) | Unit, integration and browser checks |
| [scripts](scripts) | Optional Sarvam smoke check |

See the [contribution guidance](CONTRIBUTING.md) and [security policy](SECURITY.md).

## Team

**[Hitesh Kumar](https://github.com/erhiteshkumar)** — sole builder: product, voice pipeline, coaching, VoiceLab, interface and deployment.

## Security, privacy and beta confidentiality

- Use synthetic scenarios and prompts. The only personal document the app accepts is a resume the learner chooses to upload. Keep real customer records, personal identifiers and private Synergon Suite code out of the repository.
- Keep Indus keys and beta credentials server-side. Never commit secrets, private beta documentation, restricted endpoints or unapproved audio.
- Before enabling live sessions, validate audio type and duration, cap turns and credit usage, and label AI-generated speech. Provide cached replay when live usage is limited.

---

## Copyright

Copyright © 2026 **Hitesh Kumar & Synergon AI Private Limited**. All rights reserved.

This repository is publicly available for hackathon evaluation and review purposes.

No permission is granted to reproduce, modify, redistribute, sublicense, or commercially exploit this software without prior written permission from the copyright holders, except as permitted by applicable law or GitHub's Terms of Service.

Third-party libraries, Sarvam AI APIs, and any beta-tester model materials remain the property of their respective owners and are governed by their respective terms of service.
