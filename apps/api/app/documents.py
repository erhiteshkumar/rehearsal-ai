"""Check a resume file before it can use any credits. The file is never stored."""
import io
import re
import zipfile

from fastapi import HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pypdf import PdfReader

MAX_BYTES = 5 * 1024 * 1024
MAX_PAGES = 5
WORDS_PER_PAGE = 500
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
NAMES = {"application/pdf": "resume.pdf", DOCX: "resume.docx", "image/png": "resume.png", "image/jpeg": "resume.jpg"}
TOO_LONG = f"Keep the resume to {MAX_PAGES} pages or fewer."


async def uploaded_resume(request: Request) -> tuple[bytes, str, int]:
    """Return the file, its type and how many pages to budget for."""
    kind = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if kind not in NAMES:
        raise HTTPException(415, "Upload a PDF, Word (.docx), PNG or JPG file.")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "Keep the file under 5 MB.")
    # Parsing can be slow, so keep it off the event loop.
    return bytes(data), kind, await run_in_threadpool(count_pages, bytes(data), kind)


def count_pages(data: bytes, kind: str) -> int:
    pages = 0
    try:
        if kind == "application/pdf" and data.startswith(b"%PDF-"):
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise HTTPException(422, "Remove the password from the PDF, then upload it again.")
            pages = len(reader.pages)
        elif kind == DOCX and data.startswith(b"PK"):
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                # Check the unpacked size first, because a small file can expand enormously.
                if sum(item.file_size for item in archive.infolist()) > 10 * MAX_BYTES:
                    raise HTTPException(413, "The Word file is too large.")
                text = re.sub(rb"<[^>]+>", b" ", archive.read("word/document.xml"))
            pages = -(-max(len(text.split()), 1) // WORDS_PER_PAGE)
        elif (kind == "image/png" and data.startswith(b"\x89PNG\r\n")) or (kind == "image/jpeg" and data.startswith(b"\xff\xd8\xff")):
            pages = 1
    except HTTPException:
        raise
    except Exception:  # A damaged file can fail anywhere inside a parser.
        pages = 0
    if not pages:
        raise HTTPException(422, "The file could not be opened. Check it and upload it again.")
    if pages > MAX_PAGES:
        raise HTTPException(422, TOO_LONG)
    return pages
