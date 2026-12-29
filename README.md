# Rehearsal AI + VoiceLab

> **Practise real conversations before they happen.**

[![CI](https://github.com/erhiteshkumar/rehearsal-ai/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/erhiteshkumar/rehearsal-ai/actions/workflows/ci.yml)
![Copyright](https://img.shields.io/badge/Copyright-All%20Rights%20Reserved-blue)

**[Try the live demo](https://rehearsal.hisabai.in)** · **[Watch the 3-minute video](https://youtu.be/Rp4GjEED464)** · **[Practise an interview](https://rehearsal.hisabai.in/#interview)** · **[Open VoiceLab](https://rehearsal.hisabai.in/#voicelab)**

The video is from 26 December 2026. Most of the languages and the customer’s Beta voice were added later.

An entry for the [Sarvam AI Year-End Hackathon](https://www.sarvam.ai/year-end-hackathon), **Beta Testers (Early Access)** track.

- **Support calls:** practise a difficult call with an AI customer whose mood reacts to what you say, then get a coaching report. Runs in Hindi and Hinglish, English, Tamil, Telugu, Bengali, Gujarati, Kannada, Punjabi, Malayalam, Odia and Marathi.
- **Resume interviews:** upload a resume, see how it matches a job, and practise the interview in English.
- **VoiceLab:** a blind listening test that compares two AI voices reading the same lines, in Hindi and Hinglish, English, Tamil, Telugu, Bengali, Gujarati, Kannada and Punjabi.

![A finished Quick-Test: the customer has moved from frustrated to relieved after two replies](.github/images/conversation.png)

**Contents:** [Try it](#try-it-in-a-minute) · [The problem](#the-problem) · [Architecture](#architecture) · [How it works](#how-it-works) · [Results](#results) · [Getting started](#getting-started) · [Live mode](#live-mode) · [Security](#security-and-privacy)

## Try it in a minute

1. Choose **Judge Quick-Test**. Two recorded agent replies play through the real pipeline in about half a minute, so no microphone is needed.
2. Watch Rohan, the customer, move from frustrated to neutral to relieved. The page shows the probabilities behind each change and the time taken by each stage.
3. Choose **See coaching report** for a score, the replies that earned it, a suggested reply and a next exercise.
4. Open **Resume interview** and choose **Use the sample resume** to see a match and start an interview stage.
5. Open **VoiceLab** and pick the voice that fits each mood better. The voice names stay hidden until you finish the mood pairs.

To reply in your own words, by voice or text, choose **Live conversation**. The demo has a fixed number of live attempts. If they run out, the **Scripted preview**, the sample resume match and VoiceLab still work.

| Coaching report | Resume interview | VoiceLab |
| --- | --- | --- |
| ![Coaching report scoring 100 out of 100, with the replies that earned each point](.github/images/report.png) | ![A sample resume scoring 79 out of 100 against a job, with a quote for each requirement and three interview stages](.github/images/interview.png) | ![VoiceLab asking which of two hidden voices sounds more frustrated](.github/images/voicelab.png) |

## The problem

A customer switches between Hindi and English while asking about a delayed ₹1,499 order. Can a support agent acknowledge the frustration, confirm the order ID and offer a realistic next step, without promising a refund they cannot authorise?

Practising that takes a partner who reacts to the agent’s words. The partner’s voice also has to keep the amount and order ID correct as its tone changes. **Rehearsal AI** provides the partner. **VoiceLab** tests the voice.

## Architecture

Teal parts run on our server. Orange parts are Sarvam AI models, reached only from the server. The dashed box is Token Factory.

```mermaid
flowchart TB
    accTitle: Rehearsal AI architecture
    accDescr: The browser talks to a Next.js app, which forwards requests to FastAPI. FastAPI runs conversations, coaching reports, resume interviews and VoiceLab. The first three call Sarvam AI models. Prism and Sarvam 105B run on Token Factory.

    browser["<b>Browser</b><br/>voice, text, resume, votes"]

    subgraph server[" "]
        web["<b>Next.js web app</b><br/>pages and API proxy"]
        api["<b>FastAPI</b><br/>checks input, sessions and spending limits"]
        db[("<b>SQLite</b><br/>sessions, budget, votes")]
        turn["<b>Conversation</b><br/>calls in 11 languages,<br/>interviews in English"]
        coach["<b>Coaching report</b><br/>score, quotes, better reply"]
        interview["<b>Resume interview</b><br/>details, job match, stages"]
        lab["<b>VoiceLab</b><br/>blind pairs of saved clips<br/>in 8 languages"]
    end

    subgraph sarvam[" "]
        saaras["<b>Saaras</b><br/>speech to text"]
        subgraph factory[" "]
            prism["<b>Prism</b><br/>yes/no probabilities"]
            llm["<b>Sarvam 105B</b><br/>dialogue and rewrites"]
            name["<b>Token Factory</b>"]
        end
        bulbul["<b>Beta voice</b> for support calls<br/><b>Bulbul Flash</b> for interviews<br/>and as backup"]
        doc["<b>Document AI</b><br/>reads the resume"]
    end

    browser <-->|HTTPS| web
    web <--> api
    api <--> db
    api --> turn & coach & interview & lab

    turn -->|"1 · if spoken"| saaras
    turn -->|"2 · judge the reply"| prism
    turn -->|"3 · write the answer"| llm
    turn -->|"4 · speak it"| bulbul
    coach --> prism & llm
    interview --> prism & llm & doc

    %% The name sits below its models, where no arrow crosses it.
    prism & llm ~~~ name

    %% Keeps the bottom corner clear of GitHub's zoom buttons.
    name ~~~ space["&nbsp;<br/>&nbsp;<br/>&nbsp;<br/>&nbsp;<br/>&nbsp;<br/>&nbsp;<br/>&nbsp;<br/>&nbsp;"]

    classDef ours fill:#ccfbf1,stroke:#0f766e,color:#162e2b
    classDef theirs fill:#ffedd5,stroke:#c2410c,color:#162e2b
    classDef plain fill:#faf9f5,stroke:#57534e,color:#162e2b
    class web,api,turn,coach,interview,lab ours
    class saaras,prism,llm,bulbul,doc theirs
    class browser,db plain
    style space fill:none,stroke:none
    style name fill:none,stroke:none
    style server fill:transparent,stroke:#0f766e
    style sarvam fill:transparent,stroke:#c2410c
    style factory fill:transparent,stroke:#c2410c,stroke-dasharray:5 4
```

**One reply, step by step**

1. **Saaras** transcribes a spoken reply. Typed replies skip this step.
2. **Prism** gives the probability that the reply acknowledges the problem, offers a next step, is dismissive or breaks the rules.
3. **Mood rules** in our own code use those probabilities to move the customer’s mood by at most one step.
4. **Sarvam 105B** writes the customer’s next line from the case facts and the new mood. Facts only the agent should know are never sent to it, and the line is checked against the case facts.
5. **The Beta voice** speaks the customer’s line, with Bulbul Flash as backup. Interviews use Bulbul Flash. If no voice works, the learner still gets the text.

Prism and Sarvam 105B run on [Token Factory](https://docs.sarvam.ai/api/token-factory), Sarvam’s service for language and decision models. They judge replies, write the customer’s lines and power the coaching and resume match.

The Sarvam key stays on the server. VoiceLab plays saved clips, so visitors’ votes never call Sarvam.

| Path | Responsibility |
| --- | --- |
| [apps/web](apps/web) | Next.js, React and Tailwind interface, and the API proxy |
| [apps/api](apps/api) | FastAPI routes, sessions and spending limits |
| [packages](packages) | Shared Python contracts, scenario loader, Sarvam adapters, and the mood, voice and evaluation engines |
| [scenarios](scenarios) | Scripted conversations, translations, the sample interview and JSON Schema |
| [benchmarks](benchmarks) | VoiceLab lines, the recording runner and full results |
| [scripts](scripts) | Quick-Test recordings and the optional Sarvam check |
| [tests](tests) | Unit, integration and browser tests |

## How it works

### Coaching report

Each criterion earns 0–4 points from two yes/no checks worth 2 points each. Prism answers all ten checks for every reply, and 60% or more counts as yes. Order IDs and rupee amounts are also compared exactly. The report quotes the replies that earned or lost points.

| Criterion | What the reviewer looks for |
| --- | --- |
| Acknowledgement | Recognises the inconvenience caused by the delay. |
| Clarification | Checks the order ID or asks for missing details. |
| Accuracy | Preserves the supplied facts and avoids unsupported promises. |
| Solution quality | Offers a feasible remedy within the scenario’s rules. |
| Next steps | Confirms who will act and when the customer can expect an update. |

**Score out of 100** = (sum of the five scores / 20) × 100. For example, 16 points gives 80/100.

Sarvam 105B then rewrites one reply. The app shows the rewrite only if it keeps the case facts, passes the rule checks and fixes something the learner missed, if there was anything to fix.

### Resume interview

1. **Upload a resume** (PDF, Word, PNG or JPG, up to 5 pages and 5 MB) and paste the job requirements. Document AI reads the resume and 105B lists what the job asks for.
2. **Correct the details.** Nothing is scored until the learner has checked what was read.
3. **See the match.** Prism marks each requirement as Shown, Partly shown or Not found. Must-haves count double and Partly shown earns half. Quotes are copied from the resume details, never written by the AI.
4. **Choose a stage:** HR screening, Role skills or Hiring manager. Each has five questions, with follow-ups based on the answers.
5. **Read the report** on relevance, examples, the learner’s own part, results and clarity, plus job requirements they never mentioned.

Interviews have no AI rewrite: in all three live tests, it added claims the candidate never made. The report keeps the learner’s own words and adds sentences with blanks, such as “As a result, [what changed].”

### The two voices

VoiceLab compares Bulbul Flash with an unreleased voice, which is only ever labelled “Beta”. On the live site, the support customer also speaks with Beta, so the learner can hear his mood. If Beta fails, Bulbul Flash speaks instead and the page says so. Interviews use Bulbul Flash.

## Results

These are small, early tests from 25 to 28 December 2026, not benchmarks.

| Test | What happened |
| --- | --- |
| Quick-Test on the live site, in Hindi | The customer reached relieved. With Bulbul Flash, the two spoken replies took 1.6 and 1.3 seconds and the report 0.4 seconds. The order ID and the 5:00 deadline were transcribed correctly. |
| Quick-Test in ten more languages | One full run in each reached relieved, with the order ID and deadline transcribed correctly. Odia passed on its second run, after its sample apology was made clearer. |
| Resume interview, with a made-up resume | The match took 0.9 seconds, each of two replies 1.9 seconds and the report 0.8 seconds. |
| VoiceLab accuracy, 88 clips | No failed requests. Saaras heard every checked amount, date and ID correctly in both voices. |
| VoiceLab listeners, in Hindi | On frustrated lines, 8 of 10 listeners by 26 December leaned towards Beta, 1 towards Flash and 1 neither way. |

The listener result is an early sign that Beta conveys frustration better, not proof. Only 3 of the 10 finished the round, and half of the 8 leans rest on a single vote. The relieved lines went the other way, with 4 votes for Flash and 2 for Beta. See the [full VoiceLab method and results](benchmarks/README.md).

<details>
<summary><b>Live checks for each Sarvam product</b></summary>

| Product | Live check on 25 or 26 December 2026 |
| --- | --- |
| Mayura / Sarvam Translate (`mayura:v1`) | Translated an English delayed-order complaint into Hindi. |
| Bulbul Flash (`bulbul:v4-flash`) | Synthesised a Hindi order complaint as WAV audio. |
| Saaras (`saaras:v4`) | Transcribed the synthetic clip in code-mixed mode. The amount appeared as digits in one run and Hindi words in another. |
| Sarvam Prism (`sarvam-prism`) | Returned a probability for whether a sample agent reply acknowledged the delay. |
| Sarvam 105B (`sarvam-105b`) | Generated a complete Hindi customer reply preserving the synthetic order ID `RH-2048`. |
| Document AI Extract (`sarvam-vision-v1`) | Read a made-up one-page PDF resume in 11 seconds. Its jobs, skills, dates and education were all correct. |

The app uses all of these except translation, which has a working adapter but no screen yet.

With the Beta voice, the server spent 1.2 and 1.3 seconds on the two Hindi Quick-Test replies, and 1.6 and 1.7 seconds in Tamil. These were timed differently from the Bulbul Flash run, so they do not show which voice is faster. A real microphone reply was checked on a local copy.

</details>

### Current limits

- There is one support scenario, and interviews are in English only.
- The 60% cut-off has not been calibrated against human scores. The job match is a practice estimate, not a hiring decision.
- Coaching assesses what was said. It cannot judge pronunciation or how the learner felt.
- Native speakers have not yet reviewed the wording in the ten added languages.
- Accuracy, typical speed and cost still need proper benchmarking.

## Getting started

You need Node.js 22.18 or newer, npm, Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/erhiteshkumar/rehearsal-ai.git
cd rehearsal-ai
npm ci
uv sync --locked --all-packages
npm run dev
```

Or run `docker compose up --build`. Then open [localhost:3000](http://localhost:3000).

A fresh copy runs the scripted preview and the sample resume match without any credentials. Live modes need a [Sarvam key and a budget](#live-mode). VoiceLab needs recordings that are not in the repository, so try it on the [live demo](https://rehearsal.hisabai.in/#voicelab). The [interactive API docs](http://localhost:3000/api/docs) list every route.

| Command | Purpose |
| --- | --- |
| `npm test` | Run offline adapter, contract and FastAPI tests. |
| `npm run typecheck` | Check TypeScript. |
| `npm run build` followed by `npm start` | Build the web app and start both services. |
| `npm run test:e2e` | Exercise the built app in a browser. Run `npx playwright install chromium` and `npm run build` first. |
| `npm run samples:quick-test` | List the missing Quick-Test replies. Add `-- --run` to record them with Bulbul Flash, one billable request each and up to 22 in total. |
| `npm run smoke:sarvam` | Make one optional billable translation request. Set `SARVAM_API_KEY` in `.env.local` first. |
| `npm run smoke:sarvam -- --turn` | Make four optional billable requests using Bulbul Flash, Saaras, Prism and 105B. |

Tests and CI run offline and need no Sarvam key.

## Live mode

Live calls are off until you set a key and a budget. Copy [.env.example](.env.example) to `.env.local`, set `SARVAM_API_KEY` and all three limits, then restart. With Docker, use `docker compose --env-file .env.local up --build`. Browsers allow the microphone only on HTTPS or localhost.

| Setting | Purpose |
| --- | --- |
| `LIVE_TURN_LIMIT` | Total live attempts allowed |
| `LIVE_BUDGET_MILLICREDITS` | Total credits the app may reserve. 1,000 millicredits equal one credit. |
| `LIVE_TURN_MILLICREDITS` | Amount reserved for each attempt. Set it above the real cost of the combined calls. |

<details>
<summary><b>How limits and budgets work</b></summary>

- Reservations include failed attempts and are independent of your Sarvam balance. Restarts and new sessions do not reset them. To add capacity, raise both totals. Do not delete the database.
- By default, each browser gets 12 attempts an hour and each API peer 60. Session starts are capped at twice each rate.
- A support call ends at relief or after six replies, and an interview after five. A session handles one reply at a time.
- A coaching report counts as one attempt, although it calls Prism once per reply, then 105B, then Prism again. Interview reports skip 105B. Opening a saved report again is free.
- A resume upload counts as one attempt and reserves 1.18 credits a page plus two attempt reserves.
- A spoken opening line reserves the same amount as an attempt but does not count as one. The customer’s opening is reused until the API restarts.
- Data is kept in `private/live.sqlite3`, or in the `live-data` volume with Compose. Run on one host, because separate copies do not share limits.

</details>

<details>
<summary><b>Quick-Test recordings and the Beta voice</b></summary>

The Judge Quick-Test needs two agent replies for each language in `scenarios/customer-support/samples/`, named like `delayed-order-1.wav` for Hindi and `delayed-order-ta-IN-1.wav` for the others. Create them with `npm run samples:quick-test -- --run`, or record your own as 16-bit mono WAV. The page labels these clips as AI-generated, so change that label if you use a human recording. Git and the Docker images exclude them, so copy them to a server separately once they are approved for publication.

The customer speaks with Bulbul Flash unless the private Beta settings in [.env.example](.env.example) are set.

</details>

<details>
<summary><b>Session API</b></summary>

| Request | Purpose |
| --- | --- |
| `POST /api/sessions` | Start a conversation. The browser cookie owns it. |
| `GET /api/sessions/{id}` | Resume it |
| `POST /api/sessions/{id}/turns` | Send a typed reply, such as `{"version": 0, "reply": "Sorry for the delay."}` |
| `POST /api/sessions/{id}/turns/audio?version=0` | Send a WAV recording as the body, with `Content-Type: audio/wav` |
| `POST /api/sessions/{id}/finish` | End it early |
| `POST /api/sessions/{id}/report` | Get the coaching report |

Always send the latest `version`. On HTTP 409, reload the session before trying again.

</details>

<details>
<summary><b>Deploying to a public domain</b></summary>

[docker-compose.https.yml](docker-compose.https.yml) adds HTTPS with Caddy. Point your domain at the server, open ports 80 and 443, then run:

```bash
DOMAIN=example.com docker compose --env-file .env.local -f docker-compose.yml -f docker-compose.https.yml up --build -d
```

Copy the Quick-Test recordings and `benchmarks/cache/voicelab/` to the server first, because Git ignores them.

</details>

## Security and privacy

- **Consent first:** the app asks before it records audio or sends a resume to Sarvam. AI-generated speech is labelled.
- **Little is kept:** the app never stores recordings or resume files. Conversations and extracted details expire after an hour. Sarvam may keep an uploaded resume for up to 45 days.
- **Keys stay on the server.** The app limits attempts and spending, and checks each recording’s format, length and sound level before reserving any budget.
- **Synthetic data only:** use made-up details in support conversations. The only personal document the app accepts is a resume the learner chooses to upload. The AI is told to leave out their name, contact details, age, gender and photo.
- **Beta confidentiality:** never commit secrets, private beta documentation, restricted endpoints or unapproved audio.

See the full [security policy](SECURITY.md) and [contribution guidance](CONTRIBUTING.md).

## Team

**[Hitesh Kumar](https://github.com/erhiteshkumar)** — sole builder: product, voice pipeline, coaching, VoiceLab, interface and deployment.

## Copyright

Copyright © 2026 **Hitesh Kumar & Synergon AI Private Limited**. All rights reserved.

This repository is publicly available for hackathon evaluation and review purposes.

No permission is granted to reproduce, modify, redistribute, sublicense, or commercially exploit this software without prior written permission from the copyright holders, except as permitted by applicable law or GitHub's Terms of Service.

Third-party libraries, Sarvam AI APIs, and any beta-tester model materials remain the property of their respective owners and are governed by their respective terms of service.
