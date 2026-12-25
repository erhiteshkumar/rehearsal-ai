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

Live text conversations send replies to Sarvam and store the transcript, mood and turn count in a private SQLite database. Audio is returned to the browser and is not saved in the database. Sessions expire one hour after creation. Expired rows and hourly rate events are removed on subsequent database activity. Aggregate budget counters persist. Limit database and backup access to the API operator and exclude this directory from public assets.

A random HttpOnly SameSite cookie binds a session to its browser. Serve via HTTPS with `LIVE_SECURE_COOKIE=1` in production. Browser and peer quotas use hashed identifiers. The peer is the API connection address, so clients behind the same Next.js proxy share that cap. Configure a trusted edge rate limit for public deployments. The API does not rely on browser-supplied forwarded headers for identity.

Before accepting microphone input, obtain recording consent and validate upload size, duration and media type. Confirm beta publication permissions before sharing clips or model details.
