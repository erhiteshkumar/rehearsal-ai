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

Before adding live voice routes, obtain recording consent, disclose AI audio, validate upload size, duration and media type, and enforce per-session and per-client limits. Define retention and deletion rules before persisting any session data. Confirm beta publication permissions before sharing clips or model details.
