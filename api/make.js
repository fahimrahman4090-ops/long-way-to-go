export default function handler(req, res) {
  res.status(200).json({error: "Clip rendering runs locally (FFmpeg + long jobs do not fit Vercel serverless). Clone the GitHub repo and run: python3 app.py, then open http://127.0.0.1:8771"});
}
