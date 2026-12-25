# Rehearsal AI + VoiceLab

> **Practise real conversations before they happen.**

![Copyright](https://img.shields.io/badge/Copyright-All%20Rights%20Reserved-blue)

**Day 1** · [![CI](https://github.com/erhiteshkumar/rehearsal-ai/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/erhiteshkumar/rehearsal-ai/actions/workflows/ci.yml)

The browser offers a scripted preview, opt-in live conversations by voice or text with AI voice replies, a one-click Judge Quick-Test that needs no microphone, and a coaching report for finished live conversations. The Python adapters have passed live checks with five Sarvam products using synthetic data. One live Quick-Test on 25 December 2026 completed two spoken turns through Saaras, Prism, 105B and Bulbul. A live microphone reply has also been checked. Three live coaching reports returned scores, but their suggested rewrites were cut off. A fix for that has not been checked live yet. VoiceLab is still planned for the [Sarvam AI Year-End Hackathon](https://www.sarvam.ai/year-end-hackathon).

## Verified integrations

| Product | Live check on 25 December 2026 |
| --- | --- |
| Mayura / Sarvam Translate (`mayura:v1`) | Translated an English delayed-order complaint into Hindi. |
| Bulbul Flash (`bulbul:v4-flash`) | Synthesised a Hindi order complaint as WAV audio. |
| Saaras (`saaras:v4`) | Transcribed the synthetic clip in code-mixed mode. The amount appeared as digits in one run and Hindi words in another. |
| Sarvam Prism (`sarvam-prism`) | Returned a probability for whether a sample agent reply acknowledged the delay. |
| Sarvam 105B (`sarvam-105b`) | Generated a complete Hindi customer reply preserving the synthetic order ID `RH-2048`. |

These checks demonstrate API access and response handling. Accuracy, latency distributions and costs still need benchmarking. The [live check script](scripts/smoke_test.py) keeps speech and transcripts in memory and uses a fixed agent reply for Prism and 105B. CI uses offline fixtures and requires no Sarvam credentials.

## The problem

A customer switches between Hindi and English while asking about a delayed ₹1,499 order. Can a support agent acknowledge the frustration, confirm the order ID and offer a realistic next step without promising a refund they cannot authorise?

Practising that exchange takes a partner who can react to the agent’s words. A useful simulator also needs to preserve details such as the amount and order ID as the speaker’s tone changes. **Rehearsal AI** will let learners practise the conversation. **VoiceLab** will test whether the generated speech preserves those details and conveys the intended emotion.

## Hackathon track and scope

**Target track — Beta Testers (Early Access).** First verify which model, speakers, expressive controls and publication permissions are available. Bulbul Flash is the verified baseline and planned fallback. Public comparisons depend on permission to publish the relevant outputs. The app will identify the active model and flag fallback runs in the results.

**Fallback — Resolution 04 (Learn a New Skill).** If beta access is delayed or restricted by the morning of 26 December IST, focus the submission on conversation practice with Flash and transcript-based coaching. Submit under one track and report only models actually tested.

The first scenario is Hindi/Hinglish customer-support de-escalation. If the core experience is stable, add a second scenario such as Kannada shopping with language hints or an Indian-English behavioural interview.

## Planned judge walkthrough

The goal is to complete a conversation and review the coaching report in under 60 seconds, with or without a microphone.

1. Choose **Live Mic** for push-to-talk or **Judge Quick-Test** for prerecorded sample turns. Text input will also be available.
2. Respond to the delayed-order complaint. Watch the simulated customer’s state, transition probability and response latency. A successful exchange might progress from frustrated to neutral to relieved.
3. End the session to review transcript evidence, one improved reply and one exercise for the next attempt.
4. Open VoiceLab to compare permitted, cached speech samples in a blind listening test.

### Coaching rubric

Each criterion earns 0–4 points from two yes/no checks worth 2 points each. Prism answers all ten checks for every reply, and 60% or more counts as yes. That cut-off has not been calibrated against human scores yet. The report quotes the replies that earned or lost the points. Order IDs and rupee amounts are also compared exactly.

Sarvam 105B then rewrites one reply. The app shows the rewrite only if it keeps the case facts, passes the rule checks and fixes something the learner missed.

| Criterion | What the reviewer looks for |
| --- | --- |
| Acknowledgement | Recognises the inconvenience caused by the delay. |
| Clarification | Checks the order ID or asks for missing details. |
| Accuracy | Preserves the supplied facts and avoids unsupported promises. |
| Solution quality | Offers a feasible remedy within the scenario’s rules. |
| Next steps | Confirms who will act and when the customer can expect an update. |

**Score out of 100** = (sum of the five scores / 20) × 100. For example, 16 points gives 80/100. Coaching assesses observable replies only. A transcript alone cannot establish a learner’s psychological state or phoneme-level pronunciation.

## Planned architecture

| Component | Role |
| --- | --- |
| Browser and server API | Accept microphone, sample or text turns. Keep credentials on the server and enforce session limits. |
| Saaras | Transcribe spoken turns and independently transcribe generated clips for VoiceLab. Text turns skip speech recognition. |
| Sarvam Prism | Estimate probabilities for permitted character state changes and rubric decisions. |
| Sarvam 105B | Generate a concise reply using the scenario facts and character state. |
| Bulbul | Synthesise the reply using supported voice controls. Fall back to Flash when needed. |
| Mayura / Sarvam Translate | Provide optional translation and transliteration hints for regional scenarios. |

The browser will play the reply and show time spent at each stage. The benchmark runner will record synthesis outcomes separately so that replaying a cached clip requires no new synthesis call.

## VoiceLab evaluation plan

[Two synthetic prompts](benchmarks/datasets/adversarial/delayed-order.json) seed the planned benchmark.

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

| Command | Purpose |
| --- | --- |
| `npm test` | Run offline adapter, contract and FastAPI tests. |
| `npm run typecheck` | Check TypeScript. |
| `npm run build` followed by `npm start` | Build the web app and start both services. |
| `npm run test:e2e` | Exercise the built app in a browser. Run `npx playwright install chromium` and `npm run build` first. |
| `npm run samples:quick-test` | Record the two Quick-Test replies with Bulbul Flash. Makes up to two billable requests. |
| `npm run smoke:sarvam` | Make one optional billable translation request. Set `SARVAM_API_KEY` in `.env.local` first. |
| `npm run smoke:sarvam -- --turn` | Make four optional billable requests using Bulbul Flash, Saaras, Prism and 105B. |

Both commands read `SARVAM_API_KEY` from the shell or the root `.env.local`. Copy `.env.example` to `.env.local` if needed. An amount warning indicates an unexpected transcript format or value and requires review. The check recognises the sample amount in digits and a specific Hindi word form.

### Optional live conversations

Set the server key and all three positive budget settings in the root `.env.local` using [.env.example](.env.example). Restart the API or use `docker compose --env-file .env.local up --build`. The scripted preview stays free. Live conversations use synthetic practice data only. Entering live mode opens a server session. Sending a reply calls Prism, 105B and Bulbul. A spoken reply calls Saaras first.

**Speaking:** tick the consent box, then record for up to 28 seconds. The browser converts the recording to 16 kHz mono WAV. The API checks its format, size, length and sound level before reserving any budget. Browsers allow microphone access only on HTTPS or localhost.

**Judge Quick-Test:** one click opens a new session and sends two recorded agent replies through the same route. It needs live mode and both clips in `scenarios/customer-support/samples/`, named `delayed-order-1.wav` and `delayed-order-2.wav`. Create them with `npm run samples:quick-test` or record your own as 16-bit mono WAV. The page labels these clips as AI-generated, so change that label in `Live.tsx` if you use a human recording. Git and the Docker images exclude them, so a deployment needs them added separately once they are approved for publication.

- `LIVE_TURN_LIMIT` caps total attempts. `LIVE_BUDGET_MILLICREDITS` caps cumulative local reservations and `LIVE_TURN_MILLICREDITS` reserves a fixed amount per attempt. 1,000 millicredits equal one credit. Set the reserve conservatively for the combined provider calls. It is an estimate, independent of the provider balance. CLI smoke checks are separate.
- Reservations are atomic and include failed attempts. Neither restarts nor new sessions reset the counters. Raise both total limits deliberately to add capacity. Do not delete the database to restart the app.
- The rolling hourly defaults are 12 attempts per browser and 60 per API peer, shared across sessions. Session starts are capped at twice each rate. A session allows one outstanding turn and ends at relief or six successful replies. Use the scripted preview when limits are reached.
- Native workers share `private/live.sqlite3` by default. Compose uses the `live-data` volume. Use a single host with a shared local database file. Separate replicas with independent storage do not share limits. See [retention and cookie settings](SECURITY.md).

Use `POST /api/sessions` to start and `GET /api/sessions/{id}` to resume with the same cookie. Send only `{"version": 0, "reply": "Sorry for the delay."}` to `POST /api/sessions/{id}/turns`, using the latest server version. On HTTP 409, reload the session before submitting again. Send a WAV recording as the body of `POST /api/sessions/{id}/turns/audio?version=0` with `Content-Type: audio/wav`. Use `POST /api/sessions/{id}/finish` to close it early, then `POST /api/sessions/{id}/report` for the coaching report.

**Coaching report:** each new report counts as one live attempt, although it calls Prism once per reply, then 105B, then Prism again. Allow for that in `LIVE_TURN_MILLICREDITS`. The report is saved with its session, so opening it again makes no Sarvam calls.

## Project structure

| Path | Responsibility |
| --- | --- |
| [apps/web](apps/web) | Next.js, React and Tailwind interface with same-origin API forwarding |
| [apps/api](apps/api) | FastAPI health, scenario and live session routes |
| [packages](packages) | Shared Python contracts, scenario loader, Sarvam adapters and planned engine packages |
| [scenarios](scenarios) | Scripted conversations and JSON Schema |
| [benchmarks](benchmarks) | VoiceLab datasets and future runners, metrics and reports |
| [tests](tests) | Unit, integration and browser checks |
| [scripts](scripts) | Optional Sarvam smoke check |

See the [contribution guidance](CONTRIBUTING.md) and [security policy](SECURITY.md).

## Team and contributors

Team registration and contributor credits are pending. The proposed division of work covers two areas.

- **Voice and evaluation** — Sarvam integrations, character state, scoring, credit limits and VoiceLab benchmarks.
- **App and demo** — Conversation interface, scenarios, blind voting, deployment and demo recording.

Add confirmed teammate names, roles and profile links before submission.

## Security, privacy and beta confidentiality

- Use synthetic scenarios and prompts. Keep real customer records, personal identifiers and private Synergon Suite code out of the repository.
- Keep Indus keys and beta credentials server-side. Never commit secrets, private beta documentation, restricted endpoints or unapproved audio.
- Before enabling live sessions, validate audio type and duration, cap turns and credit usage, and label AI-generated speech. Provide cached replay when live usage is limited.

---

## Copyright

Copyright © 2026 **Hitesh Kumar & Synergon AI Private Limited**. All rights reserved.

This repository is publicly available for hackathon evaluation and review purposes.

No permission is granted to reproduce, modify, redistribute, sublicense, or commercially exploit this software without prior written permission from the copyright holders, except as permitted by applicable law or GitHub's Terms of Service.

Third-party libraries, Sarvam AI APIs, and any beta-tester model materials remain the property of their respective owners and are governed by their respective terms of service.
