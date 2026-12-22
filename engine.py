"""Long way to go - core clipping engine.

Clean-room implementation: long video / URL -> captioned 9:16 clips.
Only Python stdlib + ffmpeg/ffprobe. yt-dlp is used for URLs when present.
Highlight scoring: audio loudness jumps vs a rolling baseline (pure Python
RMS analysis of a 16 kHz mono WAV extracted by ffmpeg).
"""
import json, math, os, re, shutil, struct, subprocess, wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "output"

def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {(r.stderr or r.stdout)[-800:]}")
    return r

def probe(path):
    r = run(["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_format", "-show_streams", str(path)])
    d = json.loads(r.stdout)
    dur = float(d["format"].get("duration") or 0)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), {})
    return {"duration": dur, "width": v.get("width"), "height": v.get("height")}

def download(url, dest_dir):
    exe = shutil.which("yt-dlp")
    if not exe:
        raise RuntimeError("yt-dlp pawa jay nai. Install: pip install yt-dlp")
    dest_dir.mkdir(parents=True, exist_ok=True)
    out = str(dest_dir / "source.%(ext)s")
    base = [exe, "-f", "bv*[height<=1080]+ba/b[height<=1080]/b",
            "--merge-output-format", "mp4", "--write-subs", "--write-auto-subs",
            "--sub-langs", "en.*", "--convert-subs", "srt", "-o", out, url]
    try:
        run(base)
    except RuntimeError:
        # Some networks/proxies break cert verification for yt-dlp.
        run(base[:1] + ["--no-check-certificates"] + base[1:])
    files = sorted(dest_dir.glob("source.*"))
    if not files:
        raise RuntimeError("Download holo na")
    return files[0]

# ---------- captions ----------
def parse_srt(text):
    cues = []
    for block in re.split(r"\n\s*\n", text.strip()):
        m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", block)
        if not m:
            continue
        g = list(map(int, m.groups()))
        start = g[0]*3600 + g[1]*60 + g[2] + g[3]/1000
        end = g[4]*3600 + g[5]*60 + g[6] + g[7]/1000
        lines = [l.strip() for l in block.splitlines()
                 if l.strip() and "-->" not in l and not l.strip().isdigit()]
        if lines:
            cues.append({"start": start, "end": end, "text": " ".join(lines)})
    return cues

def ass_time(t):
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"

def write_ass(cues, path, heading=None):
    head = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,DejaVu Sans,64,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,6,2,2,60,60,260,1
Style: Heading,DejaVu Sans,58,&H0000FFFF,&H0000FFFF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,3,4,0,8,60,60,120,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    if heading:
        ev.append(f"Dialogue: 0,{ass_time(0)},{ass_time(4)},Heading,,0,0,0,,{heading}")
    for c in cues:
        txt = c["text"].replace("\n", " ").replace("{", "(").replace("}", ")")
        ev.append(f"Dialogue: 0,{ass_time(c['start'])},{ass_time(c['end'])},Caption,,0,0,0,,{txt}")
    path.write_text(head + "\n".join(ev) + "\n", encoding="utf-8")

def write_srt(cues, path):
    def ts(t):
        h=int(t//3600); m=int(t%3600//60); s=int(t%60); ms=int((t%1)*1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    path.write_text("\n\n".join(
        f"{i+1}\n{ts(c['start'])} --> {ts(c['end'])}\n{c['text']}"
        for i, c in enumerate(cues)) + "\n", encoding="utf-8")

def transcribe(src, log=print):
    """Optional local speech-to-text if faster-whisper is installed."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        log("Caption nai, faster-whisper-o install nai - heading chara clip hobe")
        return []
    log("Whisper diye transcribe hocche (tiny model)...")
    model = WhisperModel("tiny", device="cpu", compute_type="int8")
    segments, _ = model.transcribe(str(src), word_timestamps=False)
    return [{"start": s.start, "end": s.end, "text": s.text.strip()}
            for s in segments if s.text.strip()]

# ---------- highlight scoring ----------
def energy_series(src, work):
    wav = work / "audio.wav"
    run(["ffmpeg", "-y", "-v", "error", "-i", str(src),
         "-vn", "-ac", "1", "-ar", "16000", str(wav)])
    with wave.open(str(wav)) as w:
        n, rate = w.getnframes(), w.getframerate()
        raw = w.readframes(n)
    samples = struct.unpack(f"<{len(raw)//2}h", raw)
    step = rate // 2  # 0.5 s windows
    series = []
    for i in range(0, len(samples), step):
        chunk = samples[i:i+step]
        if not chunk:
            break
        rms = math.sqrt(sum(s*s for s in chunk) / len(chunk)) / 32768
        series.append(rms)
    return series  # index * 0.5 = seconds

def pick_moments(series, duration, count, min_len, max_len):
    # score = loudness jump vs 60 s rolling baseline + absolute loudness
    scores = []
    for i, v in enumerate(series):
        lo = max(0, i - 120)
        base = series[lo:i] or [v]
        baseline = sorted(base)[len(base)//2] + 1e-4
        scores.append(v / baseline + v * 2)
    order = sorted(range(len(scores)), key=lambda i: -scores[i])
    chosen = []
    target = min(max_len, max(min_len, (min_len + max_len) / 2))
    for idx in order:
        if len(chosen) >= count:
            break
        peak = idx * 0.5
        start = max(0.0, peak - target * 0.35)
        end = min(duration, start + target)
        start = max(0.0, end - target)
        if end - start < min(min_len, duration):
            continue
        if any(not (end <= c[0] or start >= c[1]) for c in chosen):
            continue
        chosen.append((round(start, 2), round(end, 2), round(scores[idx], 3)))
    if not chosen:  # silent / very short video: take from the start
        end = min(duration, max_len)
        chosen = [(0.0, round(end, 2), 0.0)]
    return sorted(chosen)

# ---------- render ----------
def render(src, start, end, cues, out_path, heading=None):
    work = out_path.parent
    rel = [{"start": max(0, c["start"]-start), "end": min(end-start, c["end"]-start),
            "text": c["text"]} for c in cues
           if c["end"] > start and c["start"] < end]
    ass = work / (out_path.stem + ".ass")
    write_ass(rel, ass, heading)
    write_srt(rel, work / (out_path.stem + ".srt"))
    vf = ("split[a][b];"
          "[a]scale=270:480:force_original_aspect_ratio=increase,"
          "crop=270:480,boxblur=8:3,scale=1080:1920[bg];"
          "[b]scale=1080:-2[fg];"
          f"[bg][fg]overlay=(W-w)/2:(H-h)/2,ass={ass.name}[v]")
    run(["ffmpeg", "-y", "-v", "error", "-ss", str(start), "-to", str(end),
         "-i", str(src), "-filter_complex", vf, "-map", "[v]", "-map", "0:a?",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
         str(out_path)], cwd=work)
    return rel

def make_clips(source, count=3, min_len=15, max_len=45, captions_text=None,
               job_name="job", log=print):
    job = OUTPUT / job_name
    job.mkdir(parents=True, exist_ok=True)
    if re.match(r"https?://", str(source)):
        log("Download hocche...")
        src = download(str(source), job)
    else:
        src = Path(source).resolve()
        if not src.exists():
            raise RuntimeError(f"File pawa jay nai: {src}")
    info = probe(src)
    log(f"Duration {info['duration']:.1f}s, {info['width']}x{info['height']}")
    cues = parse_srt(captions_text) if captions_text else []
    if not cues:  # captions downloaded beside a URL source, if any
        for sub in sorted(job.glob("source*.srt")):
            cues = parse_srt(sub.read_text(encoding="utf-8", errors="ignore"))
            if cues:
                log(f"Captions pawa gese: {sub.name} ({len(cues)} cue)")
                break
    if not cues:
        cues = transcribe(src, log)
    log("Audio analysis hocche...")
    series = energy_series(src, job)
    moments = pick_moments(series, info["duration"], count, min_len, max_len)
    results = []
    for i, (start, end, score) in enumerate(moments, 1):
        out = job / f"clip-{i:02d}.mp4"
        text_here = " ".join(c["text"] for c in cues
                             if c["end"] > start and c["start"] < end)
        heading = (text_here[:60] + "...") if len(text_here) > 60 else (text_here or None)
        log(f"Clip {i}: {start}s-{end}s render hocche...")
        render(src, start, end, cues, out, heading)
        results.append({"file": out.name, "start": start, "end": end,
                        "score": score, "heading": heading,
                        "srt": out.stem + ".srt"})
    report = {"source": str(source), "duration": info["duration"], "clips": results}
    (job / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False),
                                     encoding="utf-8")
    log(f"Done: {len(results)} clip -> {job}")
    return report
