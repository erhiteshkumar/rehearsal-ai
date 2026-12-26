# Security and privacy

## Reporting a problem

Use the repository’s Security tab to report a vulnerability privately if available. Otherwise, contact the maintainer privately through the contact details on [their GitHub profile](https://github.com/erhiteshkumar). If no private channel is listed, request one without disclosing the issue. Include the affected commit, expected behaviour and a minimal reproduction using synthetic data. Omit credentials, personal data and restricted materials.

## Development

- Keep the Sarvam key in `.env.local` or a server secret store. Never put secrets in client code, `NEXT_PUBLIC_*` variables, screenshots, logs or tickets.
- Use synthetic prompts only. Keep beta guides, request IDs, real transcripts, recordings and unapproved outputs outside the repository. Never put private files in `public/`, even when Git ignores them.
- Review staged changes before pushing. Enable GitHub secret scanning and push protection where available.
- If a key leaks, revoke it immediately, issue a replacement, review usage and notify the maintainer privately. Removing it from a later commit alone leaves earlier copies exposed.

## Runtime boundaries

The scripted preview uses in-memory state. It does not request microphone access, store recordings or call Sarvam. The health endpoint reports process availability only. The optional CLI checks send synthetic inputs to Sarvam. The four-call check sends generated audio back to Saaras. Both commands keep outputs in memory and print only check summaries, timing or sanitised errors.

Live conversations send typed replies and recordings to Sarvam and store the transcript, mood, turn count and any coaching report in a private SQLite database. Asking for a report sends the transcript to Sarvam again. Neither recordings nor generated audio are saved by the app, although the fixed customer opening stays in memory for reuse. Sessions expire one hour after creation. Expired rows and hourly rate events are removed on subsequent database activity. Aggregate budget counters persist. Limit database and backup access to the API operator and exclude this directory from public assets.

A resume interview sends the uploaded file and the pasted job requirements to Sarvam after the learner agrees. Sarvam may keep the file for up to 45 days. The app holds the file in memory only while sending it. It keeps the extracted details, job requirements and match in the same database, bound to one browser, and applies the same one-hour expiry. Uploads are limited to PDF, DOCX, PNG and JPG files of up to 5 MB and 5 pages. Their type and length are checked before any budget is reserved. Email addresses, links and phone numbers found in the extracted text are removed. The AI is told to leave out names, addresses, age and gender, but this is not guaranteed, so learners check the details first.

A random HttpOnly SameSite cookie binds a session, an interview and VoiceLab votes to one browser for 30 days. Serve via HTTPS with `LIVE_SECURE_COOKIE=1` in production. Browser and peer quotas use hashed identifiers. The peer is the API connection address, so clients behind the same Next.js proxy share that cap. Configure a trusted edge rate limit for public deployments. The API does not rely on browser-supplied forwarded headers for identity.

The page asks for recording consent before it enables the microphone. The API accepts only 16-bit mono WAV of 0.3 to 30 seconds and up to 3 MB, and rejects silence before calling Sarvam. Confirm beta publication permissions before sharing clips or model details.

VoiceLab stores one vote per browser and pair with the hashed browser identifier. Votes do not expire. It serves saved clips only and never calls Sarvam. The runner will not publish a report containing the private model or speaker name, and the API rejects reports with unexpected fields.
