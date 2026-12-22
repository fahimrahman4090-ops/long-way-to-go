from http.server import BaseHTTPRequestHandler
import json
class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body=json.dumps({"error":"Clip rendering runs locally (FFmpeg + long jobs do not fit Vercel serverless). Clone the GitHub repo and run: python3 app.py, then open http://127.0.0.1:8771"}).encode()
        self.send_response(200); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)
