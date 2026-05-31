# getYTscripts

Fetch YouTube video transcripts and output them as a single markdown document.

## Setup

```bash
pip install youtube-transcript-api yt-dlp spacy
python -m spacy download en_core_web_sm
```

## Usage

```bash
# Print formatted markdown to stdout (spaCy mode by default)
python3 getYTscripts.py "https://youtu.be/abc123,https://youtube.com/watch?v=xyz789"

# Write to file
python3 getYTscripts.py "url1,url2,url3" -o transcripts.md

# Choose format
python3 getYTscripts.py "url1" --format spacy   # sentences + paragraphs (default)
python3 getYTscripts.py "url1" --format basic   # paragraphs only (no NLP)
python3 getYTscripts.py "url1" --format raw     # no formatting

# Specify language preference
python3 getYTscripts.py "url1" -l en,es
```

Output format — each video gets a `# Title` heading with the transcript below:

```markdown
# Video Title One

Formatted transcript text with proper sentences and paragraphs...

# Video Title Two

Formatted transcript text...
```

## Format modes

| Mode | What it does | Dependencies |
|------|-------------|-------------|
| `spacy` | Detects sentences, capitalizes, adds periods, paragraph breaks at natural pauses | `spacy` + `en_core_web_sm` |
| `basic` | Paragraph breaks at pauses >1.5s between subtitle segments | None |
| `raw` | Raw joined text (no formatting) | None |

## How it works

1. Extracts video IDs from any YouTube URL format (watch, youtu.be, shorts, embed, live)
2. Fetches subtitle segments with timestamps via `youtube-transcript-api`
3. Falls back to `yt-dlp` auto-generated subtitles if the API is blocked
4. Formats transcript according to selected mode
5. Outputs a single markdown file with each video's title as a heading

Note: YouTube blocks cloud provider IPs. Run from a residential connection.
