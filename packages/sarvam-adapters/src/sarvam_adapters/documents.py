"""Read the fields we name from a document with Sarvam Document AI. No retries or response logging."""

import json
import re

import httpx

from .translate import SarvamError
from .turn import _post

URL = "https://api.sarvam.ai/doc-ai/v1/job/"
DONE = {"completed", "partially_completed"}
FAILED = {"failed", "rejected"}
JOB_ID = re.compile(r"[\w-]{1,100}")


class UnreadableDocument(SarvamError):
    """Document AI finished without a usable result."""


def start_extraction(document: bytes, name: str, media_type: str, schema: dict, instructions: str,
                     key: str | None, *, client: httpx.Client, timeout: float = 25) -> str:
    """Start a job and return its ID. Each page is billed, even if the result is never fetched."""
    data = _post(client, key, "/doc-ai/v1/job/extract", timeout=timeout,
                 files={"file": (name, document, media_type)},
                 data={"schema": json.dumps(schema), "instructions": instructions, "language": "en-IN",
                       "output_format": "json", "mode": "basic", "auto_orient": "true"})
    job = data.get("job_id")
    if not isinstance(job, str) or not JOB_ID.fullmatch(job):
        raise SarvamError("Missing Document AI job.")
    return job


def fetch_extraction(job: str, key: str | None, *, client: httpx.Client, timeout: float = 10) -> dict | None:
    """Return the extracted fields, or None while the job is still running. Checking is free."""
    status = _get(client, key, f"{job}/status", timeout).get("status")
    if status in FAILED:
        raise UnreadableDocument("Document AI could not read the file.")
    if status not in DONE:
        return None
    result = _get(client, key, f"{job}/results", timeout).get("result")
    if not isinstance(result, dict):
        raise SarvamError("Missing Document AI result.")
    return result


def _get(client: httpx.Client, key: str | None, path: str, timeout: float) -> dict:
    if not key or not key.strip():
        raise SarvamError("Set SARVAM_API_KEY in .env.local first.")
    try:
        response = client.get(URL + path, headers={"api-subscription-key": key.strip()},
                              timeout=timeout, follow_redirects=False)
        data = response.json() if response.is_success else None
    except (httpx.RequestError, UnicodeError):
        raise SarvamError("Sarvam request failed or timed out.") from None
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise SarvamError(f"Unexpected Document AI response, HTTP {response.status_code}.")
    return data
