from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

DEFAULT_CHURCH_NAME = "Grace Christian Fellowship Cortland"

DEFAULT_FOOTER_TEMPLATE = """---

▶️ CONNECT WITH US:
• Website: https://www.gracecny.com/
• Facebook: https://www.facebook.com/GCFCortland
• Instagram: https://www.instagram.com/gcfcortland/

Used with Permission. CCLI Church Copyright License Number: 332430 and Streaming License Number: 20133381"""

YOUTUBE_TITLE_LIMIT = 100
YOUTUBE_DESCRIPTION_LIMIT = 5000
_UNSAFE_FILENAME_RE = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')
_WHITESPACE_RE = re.compile(r"\s+")


def format_speaker_display(name: str, title: str = "") -> str:
    """Format a speaker name with an optional honorific/title for YouTube display."""
    clean_name = (name or "").strip()
    clean_title = (title or "").strip()
    if not clean_title:
        return clean_name
    if not clean_name:
        return clean_title
    if clean_name.lower().startswith(f"{clean_title.lower()} "):
        return clean_name
    return f"{clean_title} {clean_name}"


def format_speakers_display(speakers: list[dict[str, Any]]) -> str:
    """Format one or more speakers (with optional titles) for YouTube display."""
    formatted = [
        format_speaker_display(str(s.get("name") or ""), str(s.get("title") or ""))
        for s in speakers
    ]
    names = [n for n in formatted if n]
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} & {names[1]}"
    return f"{', '.join(names[:-1])} & {names[-1]}"


def format_scriptures_youtube(scriptures: list[dict[str, Any]]) -> str:
    """Format structured scripture references as 'Book Chapter:Verse; ...'."""
    parts: list[str] = []
    for ref in scriptures:
        book = str(ref.get("book") or "").strip()
        chapter = str(ref.get("chapter") or "").strip()
        verse = str(ref.get("verse") or "").strip()
        if not book or not chapter:
            continue
        parts.append(f"{book} {chapter}:{verse}" if verse else f"{book} {chapter}")
    return "; ".join(parts)


def format_date_nucleus(date_iso: str) -> str:
    """Format YYYY-MM-DD as zero-padded MM/DD/YYYY for Nucleus Sermons."""
    parsed = date.fromisoformat(date_iso.strip())
    return f"{parsed.month:02d}/{parsed.day:02d}/{parsed.year}"


def format_time_nucleus(time_24h: str) -> tuple[str, str]:
    """Convert 24-hour HH:MM into 12-hour (hh:mm, 'am'|'pm') for Nucleus."""
    raw = (time_24h or "").strip()
    try:
        hour_str, minute_str = raw.split(":", 1)
        hour = int(hour_str)
        minute = int(minute_str)
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError
    except ValueError:
        hour, minute = 9, 0
    meridiem = "pm" if hour >= 12 else "am"
    hour12 = hour % 12 or 12
    return f"{hour12:02d}:{minute:02d}", meridiem


def most_recent_sunday(today: date | None = None) -> str:
    """Return the most recent Sunday (including today if Sunday) as YYYY-MM-DD."""
    ref = today or date.today()
    # Python weekday(): Monday=0 ... Sunday=6
    days_since_sunday = (ref.weekday() + 1) % 7
    sunday = ref - timedelta(days=days_since_sunday)
    return sunday.isoformat()


def format_date_youtube(date_iso: str) -> str:
    """Format YYYY-MM-DD as M/D/YYYY without leading zeros (cross-platform)."""
    parsed = date.fromisoformat(date_iso.strip())
    return f"{parsed.month}/{parsed.day}/{parsed.year}"


def render_youtube_title(
    title: str,
    series_name: str | None = None,
    church_name: str = DEFAULT_CHURCH_NAME,
) -> dict[str, object]:
    """Render the YouTube video title and report 100-character limit status."""
    clean_title = title.strip()
    clean_series = (series_name or "").strip()
    clean_church = (church_name or DEFAULT_CHURCH_NAME).strip()

    parts = [p for p in (clean_title, clean_series, clean_church) if p]
    rendered = " | ".join(parts)
    length = len(rendered)
    return {
        "text": rendered,
        "length": length,
        "limit": YOUTUBE_TITLE_LIMIT,
        "exceeds_limit": length > YOUTUBE_TITLE_LIMIT,
    }


def render_youtube_description(
    speaker: str,
    date_iso: str,
    description: str,
    scripture: str = "",
    footer: str = DEFAULT_FOOTER_TEMPLATE,
    speaker_title: str = "",
    speakers: list[dict[str, Any]] | None = None,
    scriptures: list[dict[str, Any]] | None = None,
) -> str:
    """Render the YouTube video description matching GCF Youtube Format.txt."""
    formatted_date = format_date_youtube(date_iso)
    formatted_speakers = format_speakers_display(speakers) if speakers else ""
    display_speaker = formatted_speakers or format_speaker_display(speaker, speaker_title)
    header_block = f"Speaker: {display_speaker}\nDate: {formatted_date}"

    blocks: list[str] = [header_block]

    clean_desc = description.strip()
    if clean_desc:
        blocks.append(clean_desc)

    formatted_scriptures = format_scriptures_youtube(scriptures) if scriptures else ""
    clean_scripture = formatted_scriptures or scripture.strip()
    if clean_scripture:
        blocks.append(f"Key Scripture: {clean_scripture}")

    clean_footer = footer.strip()
    if clean_footer:
        blocks.append(clean_footer)

    return "\n\n".join(blocks)


def sanitize_filename(value: str, fallback: str = "Untitled Sermon") -> str:
    """Sanitize a string for safe folder and file names on Windows and Linux."""
    cleaned = _UNSAFE_FILENAME_RE.sub(" ", value or "")
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip(" .")
    return cleaned or fallback
