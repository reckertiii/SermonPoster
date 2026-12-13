from __future__ import annotations

from datetime import date

from app.template_engine import (
    DEFAULT_CHURCH_NAME,
    DEFAULT_FOOTER_TEMPLATE,
    format_date_nucleus,
    format_date_youtube,
    format_scriptures_youtube,
    format_speaker_display,
    format_speakers_display,
    format_time_nucleus,
    most_recent_sunday,
    render_youtube_description,
    render_youtube_title,
    sanitize_filename,
)


def test_exact_match_gcf_youtube_format():
    title_info = render_youtube_title(
        title="A Fruitful Life",
        series_name="James",
        church_name=DEFAULT_CHURCH_NAME,
    )
    assert title_info["text"] == "A Fruitful Life | James | Grace Christian Fellowship Cortland"
    assert title_info["exceeds_limit"] is False

    desc = render_youtube_description(
        speaker="Kristy Harrison",
        date_iso="2026-08-30",
        description="Living by the Spirit is always worth it!",
        scripture="Galatians 6:7-10",
        footer=DEFAULT_FOOTER_TEMPLATE,
    )
    expected = (
        "Speaker: Kristy Harrison\n"
        "Date: 8/30/2026\n"
        "\n"
        "Living by the Spirit is always worth it!\n"
        "\n"
        "Key Scripture: Galatians 6:7-10\n"
        "\n"
        "---\n"
        "\n"
        "▶️ CONNECT WITH US:\n"
        "• Website: https://www.gracecny.com/\n"
        "• Facebook: https://www.facebook.com/GCFCortland\n"
        "• Instagram: https://www.instagram.com/gcfcortland/\n"
        "\n"
        "Used with Permission. CCLI Church Copyright License Number: 332430 and Streaming License Number: 20133381"
    )
    assert desc == expected


def test_standalone_title_omits_series_slot():
    info = render_youtube_title(
        title="Resurrection Sunday",
        series_name="",
        church_name=DEFAULT_CHURCH_NAME,
    )
    assert info["text"] == "Resurrection Sunday | Grace Christian Fellowship Cortland"


def test_title_exceeds_100_chars_flagged():
    long_title = "A" * 80
    info = render_youtube_title(long_title, series_name="Series Name")
    assert info["exceeds_limit"] is True
    assert info["length"] > 100


def test_description_omits_empty_scripture_cleanly():
    desc = render_youtube_description(
        speaker="Kristy Harrison",
        date_iso="2026-01-04",
        description="God is faithful.",
        scripture="",
        footer="---",
    )
    assert desc == "Speaker: Kristy Harrison\nDate: 1/4/2026\n\nGod is faithful.\n\n---"
    assert format_date_youtube("2026-01-04") == "1/4/2026"


def test_most_recent_sunday():
    # 2026-12-06 is a Sunday
    assert most_recent_sunday(date(2026, 12, 6)) == "2026-12-06"
    # 2026-12-09 is a Wednesday -> Dec 6
    assert most_recent_sunday(date(2026, 12, 9)) == "2026-12-06"
    # 2026-12-12 is a Saturday -> Dec 6
    assert most_recent_sunday(date(2026, 12, 12)) == "2026-12-06"


def test_sanitize_filename():
    assert sanitize_filename('God: The "Alpha" / Omega?') == "God The Alpha Omega"
    assert sanitize_filename("   ...") == "Untitled Sermon"


def test_speaker_title_formatting():
    assert format_speaker_display("Kristy Harrison", "Pastor") == "Pastor Kristy Harrison"
    assert format_speaker_display("Pastor Kristy Harrison", "Pastor") == "Pastor Kristy Harrison"
    assert format_speaker_display("Kristy Harrison", "") == "Kristy Harrison"

    desc = render_youtube_description(
        speaker="Kristy Harrison",
        speaker_title="Pastor",
        date_iso="2026-12-13",
        description="Grace and peace.",
        scripture="",
        footer="---",
    )
    assert desc.startswith("Speaker: Pastor Kristy Harrison\nDate: 12/13/2026")


def test_format_speakers_display_multiple():
    assert format_speakers_display([{"name": "Kristy Harrison", "title": "Pastor"}]) == (
        "Pastor Kristy Harrison"
    )
    assert (
        format_speakers_display(
            [
                {"name": "Kristy Harrison", "title": "Pastor"},
                {"name": "Katie Stevens", "title": ""},
            ]
        )
        == "Pastor Kristy Harrison & Katie Stevens"
    )
    assert (
        format_speakers_display(
            [
                {"name": "Alice Smith", "title": "Dr."},
                {"name": "Bob Jones", "title": ""},
                {"name": "Katie Stevens", "title": ""},
            ]
        )
        == "Dr. Alice Smith, Bob Jones & Katie Stevens"
    )
    assert format_speakers_display([]) == ""


def test_format_scriptures_youtube_and_nucleus_date_time():
    assert (
        format_scriptures_youtube(
            [
                {"version": "NIV", "book": "Galatians", "chapter": "6", "verse": "7-10"},
                {"version": "ESV", "book": "Romans", "chapter": "8", "verse": ""},
            ]
        )
        == "Galatians 6:7-10; Romans 8"
    )
    assert format_date_nucleus("2026-01-04") == "01/04/2026"
    assert format_time_nucleus("09:00") == ("09:00", "am")
    assert format_time_nucleus("12:00") == ("12:00", "pm")
    assert format_time_nucleus("13:30") == ("01:30", "pm")
    assert format_time_nucleus("00:15") == ("12:15", "am")


def test_render_youtube_description_multi_speaker_and_structured_scriptures():
    desc = render_youtube_description(
        speaker="",
        date_iso="2026-12-13",
        description="United in faith.",
        scripture="",
        footer="---",
        speakers=[
            {"name": "Kristy Harrison", "title": "Pastor"},
            {"name": "Katie Stevens", "title": ""},
        ],
        scriptures=[
            {"version": "NIV", "book": "Galatians", "chapter": "6", "verse": "7-10"},
            {"version": "NIV", "book": "Romans", "chapter": "8", "verse": "1-4"},
        ],
    )
    assert desc == (
        "Speaker: Pastor Kristy Harrison & Katie Stevens\n"
        "Date: 12/13/2026\n"
        "\n"
        "United in faith.\n"
        "\n"
        "Key Scripture: Galatians 6:7-10; Romans 8:1-4\n"
        "\n"
        "---"
    )
