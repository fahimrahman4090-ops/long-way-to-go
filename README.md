# Long way to go

**Paste a link. Get captioned 9:16 clips. Free, local, no account.**

Long way to go turns long videos (YouTube / Twitch / any site yt-dlp supports,
or your own MP4) into vertical, captioned clips ready for Shorts, Reels and
TikTok. Everything runs on your own machine: no account, no subscription, no
credits, nothing uploaded anywhere.

> Live UI: https://long-way-to-go.vercel.app (demo page; clip rendering runs locally, see below)
>
> Built for bro's clipping workflow: long gameplay/stream in, ready-to-post
> vertical clips out.

---

## What it does

1. You paste a video link **or** pick a video file from your computer.
2. It analyses the audio track and finds the loudest, most exciting moments
   (sudden loudness jumps compared with the minute before them — shouts,
   explosions, hype moments).
3. It cuts those moments into clips of the length you choose.
4. Each clip is rendered at **1080×1920 (9:16)** with a blurred-fill
   background, a bold opening heading, and **burned-in captions**.
5. You download the MP4 (and an `.srt` sidecar) from the page.

## Features

- **One-click Make clips** in a local web UI, with live progress log and
  in-page clip preview + MP4/SRT download.
- **Link or file**: YouTube/Twitch/etc. links via `yt-dlp` (downloads up to
  1080p), or any local video file (MP4, MKV, MOV, WebM...).
- **Automatic highlight picking**: pure-Python audio energy analysis —
  RMS loudness in 0.5 s windows, scored against a rolling 60 s baseline,
  non-overlapping best moments win. No API key, no cloud AI.
- **Clip count and length you control**: e.g. 3 clips, 15–45 seconds each.
- **Captions, three ways** (first one that works is used):
  1. Paste your own SRT text in the UI (or `--captions file.srt` in CLI).
  2. For links, the source's own subtitles / auto-captions are downloaded
     automatically with the video.
  3. If `faster-whisper` is installed, speech is transcribed locally
     (tiny model, CPU) when no captions exist.
- **Opening heading**: the first spoken line of the clip is shown big at the
  top for the first 4 seconds — the hook.
- **Blurred-fill vertical layout**: the full frame stays visible in the
  middle, blurred copy fills top/bottom. Nothing important gets cropped.
- **CLI mode** for automation: one command, JSON report out.
- **Zero required Python packages**: standard library + FFmpeg only.
  `yt-dlp` is needed only for links, `faster-whisper` only for
  auto-transcription.

## How it finds good moments

| Signal | What it looks for |
|---|---|
| Loudness jump | A sudden boom/shout vs the rolling 60 s baseline |
| Absolute loudness | Sustained loud sections score higher |
| Non-overlap | Chosen clips never overlap each other |
| Peak placement | The peak sits ~35% into the clip, so the build-up is kept |

Honest limit: this is audio-only scoring. It does not watch the video, does
not track faces, and does not judge jokes. For gaming streams, loud =
exciting is usually true; for quiet talking videos, paste captions and check
the picks yourself.

## Install

Requirements: **Python 3.10+** and **FFmpeg** on PATH.

```bash
# 1. FFmpeg
#    Windows: winget install Gyan.FFmpeg   (or download from ffmpeg.org)
#    Ubuntu/Debian: sudo apt install ffmpeg
#    macOS: brew install ffmpeg

# 2. Optional but recommended (for links + auto captions)
pip install yt-dlp
pip install faster-whisper   # optional: local speech-to-text
```

No other install step. Clone/copy this folder anywhere and run it.

## Run

### Web UI (easiest)

```bash
cd long-way-to-go
python3 app.py
# open http://127.0.0.1:8771
```

On Windows: `py app.py`, then open the same address. Or double-click
`run.bat`. On Linux/macOS: `./run.sh`.

Paste a link or pick a file, choose clip count and min/max seconds,
optionally paste SRT captions, press **Make clips**. Clips appear on the
page with preview and download buttons.

### CLI

```bash
# From a local file, with captions
python3 app.py clip gameplay.mp4 --clips 3 --min 15 --max 45 --captions subs.srt

# From a YouTube link (needs yt-dlp)
python3 app.py clip "https://www.youtube.com/watch?v=..." --clips 5 --min 20 --max 60
```

Output lands in `output/<job-name>/`:

```
output/job/
├── clip-01.mp4      # 1080x1920, captions burned in
├── clip-01.srt      # caption sidecar for that clip
├── clip-02.mp4
├── clip-02.srt
└── report.json      # source, duration, start/end/score/heading per clip
```

## Project structure

```
long-way-to-go/
├── app.py           # web UI (stdlib http.server) + CLI
├── engine.py        # download, audio scoring, captions, ffmpeg render
├── requirements.txt # optional deps only (yt-dlp, faster-whisper)
├── run.sh / run.bat # one-click launchers
├── sample/          # test video + captions used to verify the tool
└── output/          # your clips land here
```

## Verified test (22 Dec 2026)

Tested end-to-end on a generated 90 s sample (quiet audio with two loud
bursts at 18–30 s and 52–66 s, plus an SRT):

- CLI: `python3 app.py clip sample/sample.mp4 --clips 2 --min 15 --max 30
  --captions sample/sample.srt` → picked **11.6–34.1 s** and **54.1–76.6 s**
  (both loud sections found), rendered 2 clips at **1080×1920, 22.5 s each**,
  captions burned in and verified on an extracted frame, SRT sidecars written.
- Web UI: uploaded the same file through the page → 1 clip rendered,
  preview/download served correctly.

## Roadmap / honest limits

- [ ] Word-by-word animated captions (karaoke style)
- [ ] Facecam/gameplay split layouts for streamer VODs
- [ ] Motion scoring (scene cuts / optical flow) beside audio scoring
- [ ] Caption style picker (font, colour, size, position)
- [ ] Batch mode: a folder of videos in, clips out
- Currently: one blurred-fill layout, one caption style, audio-only scoring,
  English auto-captions preferred for links.

## FAQ

**Is it really free?** Yes. It runs on your machine with open tools
(Python, FFmpeg, yt-dlp). No account, no credits.

**Does it upload my video anywhere?** No. The web UI binds to `127.0.0.1`
(your own computer only). Links are downloaded to your disk; nothing is sent
out.

**Why did it pick a boring moment?** Scoring is audio-loudness based. A loud
ad or menu music can win. Raise the clip count and keep the best, or paste
captions so headings help you judge fast.

**No captions on my clip?** The source had no subtitles and
`faster-whisper` is not installed. Paste SRT text, or
`pip install faster-whisper` and run again.

**Link download fails?** Update yt-dlp first: `pip install -U yt-dlp`.
Some sites also block downloads; a local file always works.

---

*Long way to go — because the channel is not built in a day. One clip at a
time, bro.*
