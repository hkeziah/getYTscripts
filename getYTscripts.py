"""
getYTscripts — Fetch YouTube video transcripts and output a single markdown document.

Usage:
    getYTscripts URL1,URL2,URL3                    # print markdown to stdout
    getYTscripts URL1,URL2 -o transcripts.md       # write to file
    getYTscripts URL1 --lang en,es                 # language preference chain
    getYTscripts URL1 --format spacy               # prettify with spaCy (default)
    getYTscripts URL1 --format basic               # basic paragraphing
    getYTscripts URL1 --format raw                 # raw text (no formatting)

Install dependencies:
    pip install youtube-transcript-api yt-dlp spacy
    python -m spacy download en_core_web_sm

If youtube-transcript-api is blocked (cloud IPs), falls back to yt-dlp.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path
from typing import Optional

# ── URL parsing ──────────────────────────────────────────────────────────────

def extract_video_id(url_or_id: str) -> str:
    """Extract 11-char video ID from any YouTube URL format or raw ID."""
    url_or_id = url_or_id.strip()
    patterns = [
        r'(?:v=|youtu\.be/|shorts/|embed/|live/)([a-zA-Z0-9_-]{11})',
        r'^([a-zA-Z0-9_-]{11})$',
    ]
    for pattern in patterns:
        m = re.search(pattern, url_or_id)
        if m:
            return m.group(1)
    raise ValueError(f"Could not extract video ID from: {url_or_id}")


# ── Transcript fetching ─────────────────────────────────────────────────────

def fetch_with_transcript_api(video_id: str, languages: Optional[list[str]] = None):
    """Fetch transcript using youtube-transcript-api. Returns list of {text, start, duration}."""
    from youtube_transcript_api import YouTubeTranscriptApi
    api = YouTubeTranscriptApi()
    if languages:
        segments = api.fetch(video_id, languages=languages)
    else:
        segments = api.fetch(video_id)
    return [{"text": seg.text, "start": seg.start, "duration": seg.duration} for seg in segments]


def fetch_with_ytdlp(video_id: str, languages: Optional[list[str]] = None) -> tuple[str, str]:
    """Fetch transcript using yt-dlp. Returns (title, transcript_text)."""
    lang = (languages or ["en"])[0]
    out_template = f"/tmp/yt_transcript_{video_id}"

    try:
        subprocess.run(["yt-dlp", "--version"], capture_output=True, check=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        raise RuntimeError("yt-dlp not installed. Run: pip install yt-dlp")

    result = subprocess.run(
        ["yt-dlp", "--skip-download", "--write-auto-subs", "--sub-lang", lang,
         "--convert-subs", "vtt", "--output", out_template, "--no-warnings",
         f"https://www.youtube.com/watch?v={video_id}"],
        capture_output=True, text=True, timeout=60,
    )

    vtt_files = list(Path("/tmp").glob(f"yt_transcript_{video_id}*.vtt"))
    if not vtt_files:
        srt_files = list(Path("/tmp").glob(f"yt_transcript_{video_id}*.srt"))
        if srt_files:
            return _parse_srt(srt_files[0])
        raise RuntimeError(f"yt-dlp did not produce a subtitle file.\nstderr: {result.stderr[:500]}")

    title, transcript = _parse_vtt(vtt_files[0])
    for f in Path("/tmp").glob(f"yt_transcript_{video_id}*"):
        f.unlink(missing_ok=True)
    return title, transcript


def _get_title_with_ytdlp(video_id: str) -> str:
    """Get just the video title via yt-dlp."""
    try:
        result = subprocess.run(
            ["yt-dlp", "--get-title", f"https://www.youtube.com/watch?v={video_id}"],
            capture_output=True, text=True, timeout=15,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
    except Exception:
        pass
    return video_id


def _parse_vtt(vtt_path: Path) -> tuple[str, str]:
    text = vtt_path.read_text(encoding="utf-8")
    title = ""
    title_match = re.search(r"NOTE\s+title\s*:\s*(.+)", text, re.IGNORECASE)
    if title_match:
        title = title_match.group(1).strip()
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")):
            continue
        if re.match(r"[\d:.]+ *--> *[\d:.]+", line):
            continue
        if re.match(r"^\d+$", line):
            continue
        if line.startswith("<"):
            continue
        line = re.sub(r"<[^>]+>", "", line)
        if line:
            lines.append(line)
    return title, " ".join(lines)


def _parse_srt(srt_path: Path) -> tuple[str, str]:
    text = srt_path.read_text(encoding="utf-8")
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if re.match(r"^\d+$", line):
            continue
        if re.match(r"[\d:,.]+ --> [\d:,.]+", line):
            continue
        line = re.sub(r"<[^>]+>", "", line)
        if line:
            lines.append(line)
    return "", " ".join(lines)


# ── Transcript formatting ───────────────────────────────────────────────────

_SPACY_LOADED = False
_SPACY_NLP = None

def _get_spacy():
    """Lazy-load spaCy model."""
    global _SPACY_LOADED, _SPACY_NLP
    if not _SPACY_LOADED:
        try:
            import spacy
            _SPACY_NLP = spacy.load("en_core_web_sm")
        except (ImportError, OSError) as e:
            raise RuntimeError(
                "spaCy not available. Install with:\n"
                "  pip install spacy\n"
                "  python -m spacy download en_core_web_sm\n"
                f"Error: {e}"
            )
        _SPACY_LOADED = True
    return _SPACY_NLP


def format_raw(segments: list[dict]) -> str:
    """Raw text — all segments joined with spaces (current default)."""
    return " ".join(seg["text"] for seg in segments)


def format_basic(segments: list[dict]) -> str:
    """Basic: paragraph breaks at natural pauses (gap > 1.5s between segments)."""
    if not segments:
        return ""
    paragraphs = []
    current = segments[0]["text"]
    for i in range(1, len(segments)):
        gap = segments[i]["start"] - (segments[i-1]["start"] + segments[i-1]["duration"])
        if gap > 1.5:
            paragraphs.append(current.strip())
            current = segments[i]["text"]
        else:
            current += " " + segments[i]["text"]
    paragraphs.append(current.strip())
    return "\n\n".join(paragraphs)


def format_spacy(segments: list[dict]) -> str:
    """spaCy: detect sentences, capitalize, punctuate, then paragraph by pauses."""
    nlp = _get_spacy()

    # Step 1: Group segments into paragraphs based on natural pauses (>1.5s gap)
    if not segments:
        return ""

    para_groups = []
    current_group = [segments[0]["text"]]
    for i in range(1, len(segments)):
        gap = segments[i]["start"] - (segments[i-1]["start"] + segments[i-1]["duration"])
        if gap > 1.5:
            para_groups.append(" ".join(current_group))
            current_group = [segments[i]["text"]]
        else:
            current_group.append(segments[i]["text"])
    para_groups.append(" ".join(current_group))

    # Step 2: For each paragraph, run spaCy sentence detection + capitalization
    formatted_paras = []
    for para_text in para_groups:
        doc = nlp(para_text)
        sentences = []
        for sent in doc.sents:
            s = sent.text.strip()
            if not s:
                continue
            s = s[0].upper() + s[1:]
            if s[-1] not in '.!?':
                s += '.'
            sentences.append(s)
        if sentences:
            formatted_paras.append(" ".join(sentences))

    return "\n\n".join(formatted_paras)


def format_transcript(segments: list[dict], fmt: str) -> str:
    """Apply formatting pipeline to transcript segments."""
    if fmt == "raw":
        return format_raw(segments)
    elif fmt == "basic":
        return format_basic(segments)
    elif fmt == "spacy":
        return format_spacy(segments)
    else:
        raise ValueError(f"Unknown format: {fmt}")


# ── Main pipeline ───────────────────────────────────────────────────────────

def process_video(url: str, languages: Optional[list[str]] = None,
                  fmt: str = "spacy") -> tuple[str, str]:
    """Fetch transcript for a single video URL. Returns (title, formatted_text)."""
    video_id = extract_video_id(url)
    err1 = err2 = None

    # Method 1: youtube-transcript-api (returns segments with timestamps)
    try:
        segments = fetch_with_transcript_api(video_id, languages)
        title = _get_title_with_ytdlp(video_id)
        transcript = format_transcript(segments, fmt)
        return title, transcript
    except Exception as e:
        err1 = e

    # Method 2: yt-dlp (returns plain text only — apply formatting to raw text)
    try:
        title, raw_text = fetch_with_ytdlp(video_id, languages)
        if not title:
            title = _get_title_with_ytdlp(video_id)
        # yt-dlp returns plain text; wrap as single segment for formatting
        if fmt != "raw":
            transcript = format_transcript(
                [{"text": raw_text, "start": 0, "duration": 0}], fmt
            )
        else:
            transcript = raw_text
        return title, transcript
    except Exception as e:
        err2 = e

    raise RuntimeError(
        f"Failed to fetch transcript for {url}\n"
        f"  youtube-transcript-api: {err1}\n"
        f"  yt-dlp: {err2}"
    )


def build_markdown(results: list[tuple[str, str]]) -> str:
    """Build a single markdown document from (title, transcript) pairs."""
    out = []
    for title, transcript in results:
        out.append(f"# {title}\n")
        out.append(transcript)
        out.append("")
    return "\n".join(out).strip() + "\n"


# ── CLI ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Fetch YouTube transcripts as a single markdown document."
    )
    parser.add_argument(
        "urls",
        help="YouTube URLs separated by commas (e.g., 'url1,url2,url3')",
    )
    parser.add_argument(
        "-o", "--output",
        default=None,
        help="Write output to file instead of stdout",
    )
    parser.add_argument(
        "-l", "--lang",
        default="en",
        help="Comma-separated language preference chain (default: en)",
    )
    parser.add_argument(
        "--format",
        default="spacy",
        choices=["raw", "basic", "spacy"],
        help="Transcript formatting: raw (no formatting), basic (paragraph breaks), spacy (sentences + paragraphs, default)",
    )
    args = parser.parse_args()

    urls = [u.strip() for u in re.split(r"[,;\n]+", args.urls) if u.strip()]
    if not urls:
        print("Error: No URLs provided.", file=sys.stderr)
        sys.exit(1)

    languages = [l.strip() for l in args.lang.split(",") if l.strip()]

    # Warm up spaCy if needed (loads model once)
    if args.format == "spacy":
        try:
            _get_spacy()
            print("spaCy model loaded.", file=sys.stderr)
        except RuntimeError as e:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(1)

    print(f"Scanning {len(urls)} video(s)...", file=sys.stderr)

    results = []
    errors = []
    for url in urls:
        try:
            title, transcript = process_video(url, languages, args.format)
            results.append((title, transcript))
            print(f"  ✓ {title[:60]}", file=sys.stderr)
        except Exception as e:
            errors.append((url, str(e)))
            vid_id = extract_video_id(url) if "Could not extract" not in str(e) else url
            results.append((f"ERROR: {vid_id}", f"_Failed to fetch transcript._\n\n```\n{e}\n```"))
            print(f"  ✗ {vid_id}: {str(e)[:80]}", file=sys.stderr)

    markdown = build_markdown(results)

    if args.output:
        Path(args.output).write_text(markdown, encoding="utf-8")
        print(f"\nWritten to {args.output} ({len(results)} video{'s' if len(results) != 1 else ''})", file=sys.stderr)
    else:
        print(markdown)

    if errors:
        print(f"\n⚠ {len(errors)} video(s) failed:", file=sys.stderr)
        for url, err in errors:
            print(f"  - {url}: {err.split(chr(10))[0]}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
