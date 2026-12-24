# Rehearsal AI + VoiceLab

> **Practise real conversations before they happen.**

![Copyright](https://img.shields.io/badge/Copyright-All%20Rights%20Reserved-blue)

**Project status — planning.** This repository currently contains the project plan. The app, benchmark runner, live demo and three-minute video are pending. The features and measurements below are targets for the [Sarvam AI Year-End Hackathon](https://www.sarvam.ai/year-end-hackathon).

## The problem

A customer switches between Hindi and English while asking about a delayed ₹1,499 order. Can a support agent acknowledge the frustration, confirm the order ID and offer a realistic next step without promising a refund they cannot authorise?

Practising that exchange takes a partner who can react to the agent’s words. A useful simulator also needs to preserve details such as the amount and order ID as the speaker’s tone changes. **Rehearsal AI** will let learners practise the conversation. **VoiceLab** will test whether the generated speech preserves those details and conveys the intended emotion.

## Hackathon track and scope

**Target track — Beta Testers (Early Access).** First verify which model, speakers, expressive controls and publication permissions are available. Bulbul Flash is the planned baseline and fallback. A Flash versus Pro comparison depends on confirmed Pro access. The app will identify the active model and flag fallback runs in the results.

**Fallback — Resolution 04 (Learn a New Skill).** If beta access is delayed or restricted by the morning of 26 December IST, focus the submission on conversation practice with Flash and transcript-based coaching. Submit under one track and report only models actually tested.

The first scenario is Hindi/Hinglish customer-support de-escalation. If the core experience is stable, add a second scenario such as Kannada shopping with language hints or an Indian-English behavioural interview.

## Planned judge walkthrough

The goal is to complete a conversation and review the coaching report in under 60 seconds, with or without a microphone.

1. Choose **Live Mic** for push-to-talk or **Judge Quick-Test** for prerecorded sample turns. Text input will also be available.
2. Respond to the delayed-order complaint. Watch the simulated customer’s state, transition probability and response latency. A successful exchange might progress from frustrated to neutral to relieved.
3. End the session to review transcript evidence, one improved reply and one exercise for the next attempt.
4. Open VoiceLab to compare permitted, cached speech samples in a blind listening test.

### Coaching rubric

Each criterion earns 0–4 points. The report will quote the learner’s words to justify each score.

| Criterion | What the reviewer looks for |
| --- | --- |
| Acknowledgement | Recognises the inconvenience caused by the delay. |
| Clarification | Checks the order ID or asks for missing details. |
| Accuracy | Preserves the supplied facts and avoids unsupported promises. |
| Solution quality | Offers a feasible remedy within the scenario’s rules. |
| Next steps | Confirms who will act and when the customer can expect an update. |

**Score out of 100** = (sum of the five scores / 20) × 100. For example, 16 points gives 80/100. Coaching will assess observable replies only. A transcript alone cannot establish a learner’s psychological state or phoneme-level pronunciation.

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

### Test set and controls

- Target **40–60 clips per model** across two languages, two speakers and three delivery intents, including eight repeat generations to check stability.
- Pair ordinary prompts with stress cases covering mid-sentence mood changes, code-switching, acronyms, sarcasm, pauses, sighs and laughter. Include names, dates, rupee amounts and order IDs.
- Keep text and settings identical where supported. Record the model, speaker, language, intent and repeat number for each attempt. Flag unmatched speakers because voice preference can affect the comparison.
- Log failed generations, timeouts and fallbacks separately. Report counts against all attempts and identify which successful clips contributed to each metric.

### Measurements and limits

| Measure | Method |
| --- | --- |
| Word and character error rates (WER/CER) | Transcribe every successful clip with Saaras. Divide substitutions, deletions and insertions combined by the reference word or character count. Document text normalisation and flag changes to amounts, dates and IDs separately. |
| Blind preference | Randomise playback order, hide model names and match loudness. Ask listeners about realism and fit to the intended emotion. Report vote counts alongside preferences. |
| Stability | Review repeated clips for speaker drift, pacing changes, clipped endings and inconsistent pronunciation. |
| Latency and cost | Report median and 95th-percentile time to first audio and completion, error and timeout counts, and credits per 1,000 input characters. |

Round-trip WER and CER reflect errors from both synthesis and speech recognition. Code-switching, transliteration and numeral formatting can also change the transcript. Listen to flagged clips before attributing a failure to the voice model. Use listener feedback to evaluate emotional delivery.

### Beta feedback report

**Pending benchmark runs.** The public report will include permitted model identifiers, test settings, reproducible prompts, aggregate results, WER/CER differences and a failure catalogue ranked by severity. Each case will describe the expected outcome, observed behaviour, reproduction steps and repeat frequency.

Share restricted request IDs and supporting evidence only through the authorised feedback channel. Publish audio only when the applicable terms permit it.

## Getting started

The repository can be cloned for review.

```bash
git clone https://github.com/erhiteshkumar/rehearsal-ai.git
cd rehearsal-ai
```

There is no runnable application, dependency manifest or `.env.example` yet. No API key is needed to review this plan. Verified runtime requirements, environment setup, launch commands and benchmark instructions will be added with the implementation.

## Build sprint roadmap

All dates are in December 2026 and all times are IST. Check off each day after verifying its deliverables.

- [ ] **25 Dec** — Push the first public commit, verify a real Sarvam API call, check beta permissions and record credit usage.
- [ ] **26 Dec** — Confirm the track, complete one voice turn and Judge Quick-Test, record a 30-second clip and publish the first social post.
- [ ] **27 Dec** — Implement transcript coaching, the adversarial prompt suite and the Saaras round-trip benchmark.
- [ ] **28 Dec** — Cache permitted clips, deploy the live demo with replay, test blind voting where available and publish the second social post.
- [ ] **29 Dec** — Verify setup from a fresh clone, add the live URL and three-minute video, submit feedback, target the final leaderboard update by 18:00 and complete the separate Discord submission by 21:00.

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
