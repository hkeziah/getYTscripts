# getYTscripts

Fetch YouTube video transcripts and output them as a single markdown document.

## Setup

```bash
pip install -r requirements.txt
chmod +x getYTscripts
```

## Usage

```bash
# Print markdown to stdout
./getYTscripts "https://youtu.be/abc123,https://youtube.com/watch?v=xyz789"

# Write to file
./getYTscripts "url1,url2,url3" -o transcripts.md

# Specify language preference
./getYTscripts "url1" -l en,es
```

Output format — each video gets a `# Title` heading with the transcript below:

```markdown
# Video Title One

Full transcript text...

# Video Title Two

Full transcript text...
```

## How it works

1. Extracts video IDs from any YouTube URL format (watch, youtu.be, shorts, embed, live)
2. Fetches transcript via `youtube-transcript-api` (fast, clean)
3. Falls back to `yt-dlp` auto-generated subtitles if the API is blocked
4. Outputs a single markdown file with each video's title as a heading

Note: YouTube blocks cloud provider IPs. Run from a residential connection.
