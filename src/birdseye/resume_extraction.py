"""Read local resumes and suggest skills and work experience for review."""

import re
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from pathlib import PurePath

from pypdf import PdfReader

from birdseye.skill_extraction import extract_skills

MAX_UPLOAD_MB = 5
MAX_RESUME_BYTES = MAX_UPLOAD_MB * 1024 * 1024
FORMATS = {"pdf": "application/pdf", "txt": "text/plain"}
MAX_PDF_PAGES = 20

_EXPERIENCE_HEADINGS = {"experience", "work experience", "professional experience", "employment history"}
_OTHER_HEADINGS = {"education", "skills", "projects", "certifications", "awards", "references", "volunteering"}
_JOB_LINE = re.compile(r"^(.+?)(?:\s+at\s+|\s*\|\s*)([^|]+?)(?:\s*\|\s*(.+))?$", re.IGNORECASE)
_DATE = re.compile(
    r"\b(?:\d{4}[-/]\d{2}|[A-Za-z]{3,9}\.?\s+\d{4}|\d{4}|present|current)\b", re.IGNORECASE
)


class ResumeError(ValueError):
    """An error that can be displayed in the upload form."""


@dataclass(frozen=True)
class ResumeJob:
    title: str
    company: str
    start_date: str | None = None
    end_date: str | None = None


@dataclass(frozen=True)
class ResumeDraft:
    name: str
    media_type: str
    content: bytes
    skills: tuple[str, ...]
    jobs: tuple[ResumeJob, ...]


def extract_resume(filename: str, content: bytes) -> ResumeDraft:
    name = PurePath(filename.replace("\\", "/")).name
    extension = PurePath(name).suffix.lower().lstrip(".")
    if extension not in FORMATS:
        raise ResumeError("Upload a PDF or UTF-8 text file.")
    if len(content) > MAX_RESUME_BYTES:
        raise ResumeError(f"Resume files must be {MAX_UPLOAD_MB} MB or smaller.")
    try:
        text = _pdf_text(content) if extension == "pdf" else content.decode("utf-8-sig")
    except ResumeError:
        raise
    except Exception as error:
        raise ResumeError("Could not read this resume. Try exporting it as a text-based PDF or UTF-8 text.") from error
    if not text.strip() or "\x00" in text:
        raise ResumeError("No readable text found. Upload a text-based PDF or UTF-8 text file.")
    return ResumeDraft(name, FORMATS[extension], content, tuple(extract_skills(text)), tuple(_extract_jobs(text)))


def _pdf_text(content: bytes) -> str:
    if not content.startswith(b"%PDF-"):
        raise ResumeError("This file is not a readable PDF.")
    pdf = PdfReader(BytesIO(content))
    if pdf.is_encrypted:
        raise ResumeError("Upload a PDF without password protection.")
    if len(pdf.pages) > MAX_PDF_PAGES:
        raise ResumeError(f"PDF resumes must have {MAX_PDF_PAGES} pages or fewer.")
    return "\n".join(page.extract_text() for page in pdf.pages)


def _extract_jobs(text: str) -> list[ResumeJob]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    jobs = []
    in_experience = False
    for index, line in enumerate(lines):
        heading = line.rstrip(":").casefold()
        if heading in _EXPERIENCE_HEADINGS | _OTHER_HEADINGS:
            in_experience = heading in _EXPERIENCE_HEADINGS
            continue
        if not in_experience or line.startswith(("•", "-")):
            continue
        match = _JOB_LINE.fullmatch(line)
        if match:
            title, company, dates = match.groups()
            dates = dates or (lines[index + 1] if index + 1 < len(lines) else "")
        elif index + 2 < len(lines) and _date_range(lines[index + 2]) and not _DATE.search(line):
            title, company, dates = line, lines[index + 1], lines[index + 2]
        else:
            continue
        start, end = _date_range(dates) or (None, None)
        jobs.append(ResumeJob(title.strip(), company.strip(), start, end))
    return jobs


def _date_range(text: str) -> tuple[str | None, str | None] | None:
    dates = _DATE.findall(text)
    if len(dates) != 2:
        return None
    return _month(dates[0]), _month(dates[1])


def _month(value: str) -> str | None:
    value = value.replace("/", "-").replace(".", "")
    for date_format in ("%Y-%m", "%b %Y", "%B %Y"):
        try:
            return datetime.strptime(value, date_format).strftime("%Y-%m")
        except ValueError:
            continue
    return None
