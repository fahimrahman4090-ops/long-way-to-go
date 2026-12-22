#!/usr/bin/env python3
"""Long way to go - paste a link (or pick a file), get captioned 9:16 clips.

Usage:
  python3 app.py                 # web UI at http://127.0.0.1:8771
  python3 app.py clip <file|url> [--clips 3] [--min 15] [--max 45]
                                 [--captions subs.srt] [--name myjob]
"""
import argparse, cgi, json, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

import engine

ROOT = Path(__file__).resolve().parent
JOBS = {}

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Long way to go</title><style>
body{font-family:system-ui,sans-serif;background:#0b0f1a;color:#e8ecf5;margin:0;
display:flex;justify-content:center;padding:32px 16px}
main{width:min(760px,100%)} h1{font-size:34px;margin:0 0 4px}
.sub{color:#9aa7c2;margin:0 0 24px}
.card{background:#131a2c;border:1px solid #263354;border-radius:16px;padding:20px}
label{display:block;font-size:13px;color:#9aa7c2;margin:14px 0 6px}
input,textarea{width:100%;box-sizing:border-box;background:#0b0f1a;color:#e8ecf5;
border:1px solid #263354;border-radius:10px;padding:11px;font-size:15px}
.row{display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px}
button{margin-top:20px;width:100%;padding:14px;border:0;border-radius:12px;
background:#f5c518;color:#111;font-weight:800;font-size:16px;cursor:pointer}
#log{white-space:pre-wrap;background:#0b0f1a;border:1px solid #263354;
border-radius:10px;padding:12px;margin-top:16px;min-height:44px;font-size:14px}
.clip{margin-top:18px}.clip video{width:min(320px,100%);border-radius:14px}
a{color:#f5c518}</style></head><body><main>
<h1>Long way to go</h1>
<p class="sub">Paste a long video link or pick a file. Get captioned 9:16 clips,
100% locally. No account, no upload, no credits.</p>
<div class="card">
<label>Video link (YouTube / Twitch / any yt-dlp site)</label>
<input id="url" placeholder="https://www.youtube.com/watch?v=...">
<label>...or a video file from this computer</label>
<input id="file" type="file" accept="video/*">
<div class="row">
<div><label>Clips</label><input id="count" type="number" value="3" min="1" max="20"></div>
<div><label>Min seconds</label><input id="min" type="number" value="15" min="3"></div>
<div><label>Max seconds</label><input id="max" type="number" value="45" min="5"></div>
</div>
<label>Captions (optional, paste SRT text)</label>
<textarea id="caps" rows="4" placeholder="1&#10;00:00:01,000 --> 00:00:04,000&#10;Hello everyone"></textarea>
<button id="go">Make clips</button>
<div id="log">Ready.</div><div id="out"></div>
</div></main><script>
const $=id=>document.getElementById(id);
$('go').onclick=async()=>{
 const fd=new FormData();
 fd.append('url',$('url').value); fd.append('count',$('count').value);
 fd.append('min',$('min').value); fd.append('max',$('max').value);
 fd.append('caps',$('caps').value);
 if($('file').files[0]) fd.append('file',$('file').files[0]);
 $('log').textContent='Starting...'; $('out').innerHTML='';
 const r=await fetch('/make',{method:'POST',body:fd});
 const {job,error}=await r.json();
 if(error){$('log').textContent='Error: '+error;return;}
 const poll=setInterval(async()=>{
  const s=await (await fetch('/status/'+job)).json();
  $('log').textContent=s.log.join('\\n');
  if(s.done){clearInterval(poll);
   if(s.error)$('log').textContent+='\\nError: '+s.error;
   else $('out').innerHTML=s.clips.map(c=>
    `<div class="clip"><video controls src="/output/${job}/${c.file}"></video>
     <p>${c.file} · ${c.start}s-${c.end}s ·
     <a href="/output/${job}/${c.file}" download>Download MP4</a> ·
     <a href="/output/${job}/${c.srt}" download>SRT</a></p></div>`).join('');
  }},1000);
};
</script></body></html>"""

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send_json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            body = PAGE.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)
        elif self.path.startswith("/status/"):
            job = JOBS.get(self.path.split("/")[-1])
            self.send_json(job or {"done": True, "error": "unknown job", "log": []})
        elif self.path.startswith("/output/"):
            p = (engine.OUTPUT / unquote(self.path[len("/output/"):])).resolve()
            if engine.OUTPUT.resolve() not in p.parents or not p.is_file():
                self.send_json({"error": "not found"}, 404); return
            data = p.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type",
                             "video/mp4" if p.suffix == ".mp4" else "text/plain")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers(); self.wfile.write(data)
        else:
            self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        if self.path != "/make":
            self.send_json({"error": "not found"}, 404); return
        form = cgi.FieldStorage(fp=self.rfile, headers=self.headers,
                                environ={"REQUEST_METHOD": "POST"})
        job = time.strftime("job-%Y%m%d-%H%M%S")
        url = form.getvalue("url", "").strip()
        caps = form.getvalue("caps", "").strip() or None
        count = int(form.getvalue("count", 3))
        min_len = float(form.getvalue("min", 15))
        max_len = float(form.getvalue("max", 45))
        source = url
        item = form["file"] if "file" in form else None
        if item is not None and getattr(item, "filename", ""):
            d = engine.OUTPUT / job; d.mkdir(parents=True, exist_ok=True)
            dest = d / Path(item.filename).name
            dest.write_bytes(item.file.read())
            source = str(dest)
        if not source:
            self.send_json({"error": "link ba file dao"}, 400); return
        JOBS[job] = {"done": False, "log": [], "clips": [], "error": None}
        def work():
            try:
                rep = engine.make_clips(
                    source, count, min_len, max_len, caps, job,
                    log=lambda m: JOBS[job]["log"].append(m))
                JOBS[job]["clips"] = rep["clips"]
            except Exception as e:
                JOBS[job]["error"] = str(e)
            JOBS[job]["done"] = True
        threading.Thread(target=work, daemon=True).start()
        self.send_json({"job": job})

def main():
    ap = argparse.ArgumentParser(description="Long way to go")
    sub = ap.add_subparsers(dest="cmd")
    c = sub.add_parser("clip", help="make clips from a file or URL")
    c.add_argument("source"); c.add_argument("--clips", type=int, default=3)
    c.add_argument("--min", type=float, default=15)
    c.add_argument("--max", type=float, default=45)
    c.add_argument("--captions"); c.add_argument("--name", default="job")
    s = sub.add_parser("serve", help="web UI (default)")
    s.add_argument("--port", type=int, default=8771)
    args = ap.parse_args()
    if args.cmd == "clip":
        caps = Path(args.captions).read_text(encoding="utf-8") if args.captions else None
        rep = engine.make_clips(args.source, args.clips, args.min, args.max,
                                caps, args.name)
        print(json.dumps(rep, indent=2, ensure_ascii=False))
    else:
        port = getattr(args, "port", 8771)
        print(f"Long way to go: http://127.0.0.1:{port}")
        ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()

if __name__ == "__main__":
    main()
