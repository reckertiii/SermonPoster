from __future__ import annotations

import re
from datetime import date, timedelta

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
) -> str:
    """Render the YouTube video description matching GCF Youtube Format.txt."""
    formatted_date = format_date_youtube(date_iso)
    display_speaker = format_speaker_display(speaker, speaker_title)
    header_block = f"Speaker: {display_speaker}\nDate: {formatted_date}"

    blocks: list[str] = [header_block]

    clean_desc = description.strip()
    if clean_desc:
        blocks.append(clean_desc)

    clean_scripture = scripture.strip()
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
