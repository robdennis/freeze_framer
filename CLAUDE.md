# Freeze Framer

YouTube clip downloader that creates zoom/freeze-frame video effects timed to an audio track.

## Usage

```bash
py create_zoom_clip.py --help
```

The script downloads a YouTube clip via yt-dlp, then uses FFmpeg to composite a zoom or freeze-frame effect synchronized to a separate audio file.

## Dependencies

Requires these CLI tools on PATH:
- `yt-dlp` — YouTube downloading
- `ffmpeg` / `ffprobe` — video processing and duration detection

## Public Repo

This project is publicly hosted at `robdennis/freeze_framer` and synced from the monorepo via git subtree.
