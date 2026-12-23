"""
Servidor JARVIS — núcleo do vídeo (N8N) + voz local + webhook ElevenLabs.
POST /webhook/jarvis  { "query": "..." }  ou formato tool ElevenLabs.
"""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, Response, jsonify, request, send_from_directory

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
load_dotenv(PROJECT / ".env")

sys.path.insert(0, str(ROOT))
from agent import CALENDAR, DRAFTS, process_query, _load_json  # noqa: E402

INTERFACE = ROOT / "interface"
app = Flask(__name__, static_folder=str(INTERFACE), static_url_path="")


@app.after_request
def cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    resp.headers["Access-Control-Allow-Methods"] = "GET,POST,OPTIONS"
    return resp


def _extract_query(data: dict) -> str:
    if not data:
        return ""
    # Formato simples / N8N / nosso front
    for key in ("query", "text", "message", "input"):
        if data.get(key):
            return str(data[key])
    # body aninhado
    body = data.get("body")
    if isinstance(body, dict) and body.get("query"):
        return str(body["query"])
    if isinstance(body, str) and body.strip():
        return body
    # ElevenLabs tool webhook
    params = data.get("parameters") or data.get("arguments") or {}
    if isinstance(params, dict) and params.get("query"):
        return str(params["query"])
    # fallback: primeiro campo string longo
    for v in data.values():
        if isinstance(v, str) and len(v.strip()) > 2:
            return v.strip()
    return ""


@app.route("/")
def index():
    return send_from_directory(INTERFACE, "index.html")


@app.route("/assets/<path:name>")
def assets(name):
    return send_from_directory(INTERFACE / "assets", name)


@app.route("/webhook/jarvis", methods=["POST", "OPTIONS"])
@app.route("/api/jarvis", methods=["POST", "OPTIONS"])
def jarvis_webhook():
    if request.method == "OPTIONS":
        return ("", 204)
    data = request.get_json(silent=True) or {}
    query = _extract_query(data)
    result = process_query(str(query))
    # Compat: N8N/ElevenLabs esperam "response"; docs novas usam "result"
    payload = {
        "response": result.get("response", ""),
        "result": result.get("response", ""),
        "tools": result.get("tools", []),
    }
    return jsonify(payload)


@app.route("/api/tts", methods=["POST", "OPTIONS"])
def tts():
    if request.method == "OPTIONS":
        return ("", 204)
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    if not text:
        return jsonify({"error": "text vazio"}), 400
    # Mesma voz da Viviane (TTS_VOICE), salvo override JARVIS_TTS_VOICE
    voice = (
        os.environ.get("JARVIS_TTS_VOICE")
        or os.environ.get("TTS_VOICE")
        or "pt-BR-FranciscaNeural"
    )

    async def _synth(path: str) -> None:
        import edge_tts

        await edge_tts.Communicate(text, voice).save(path)

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".mp3")
    tmp.close()
    try:
        asyncio.run(_synth(tmp.name))
        audio = Path(tmp.name).read_bytes()
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass
    return Response(audio, mimetype="audio/mpeg")


@app.route("/api/calendar.ics")
def calendar_ics():
    """Exporta agenda local (abre no Outlook/Google Calendar)."""
    events = _load_json(CALENDAR, [])
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//JARVIS//PT",
        "CALSCALE:GREGORIAN",
    ]
    for ev in events:
        uid = ev.get("id", "jarvis")
        start = (ev.get("start") or "").replace("-", "").replace(":", "")
        end = (ev.get("end") or "").replace("-", "").replace(":", "")
        if "T" in start and len(start) >= 13 and not start.endswith("Z"):
            start = start[:15]
        if "T" in end and len(end) >= 13 and not end.endswith("Z"):
            end = end[:15]
        title = (ev.get("title") or "JARVIS").replace(",", "\\,")
        lines += [
            "BEGIN:VEVENT",
            f"UID:{uid}@jarvis.local",
            f"DTSTART:{start}",
            f"DTEND:{end}",
            f"SUMMARY:{title}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    body = "\r\n".join(lines) + "\r\n"
    return Response(
        body,
        mimetype="text/calendar",
        headers={"Content-Disposition": "attachment; filename=jarvis.ics"},
    )


@app.route("/api/drafts")
def list_drafts():
    items = []
    if DRAFTS.exists():
        for p in sorted(DRAFTS.glob("draft_*.json")):
            items.append(_load_json(p, {}))
    return jsonify({"drafts": items})


@app.route("/api/health")
def health():
    tv = os.environ.get("TVBOX_HOST", "")
    return jsonify(
        {
            "ok": True,
            "name": "Viviane",
            "hud": "JARVIS",
            "unified": True,
            "openai": bool(os.environ.get("OPENAI_BASE_URL")),
            "groq": bool(os.environ.get("GROQ_API_KEY")),
            "elevenlabs_key": bool(os.environ.get("ELEVENLABS_API_KEY")),
            "tvbox_host": tv or None,
        }
    )


def main():
    host = os.environ.get("JARVIS_HOST", "127.0.0.1")
    port = int(os.environ.get("JARVIS_PORT", "8765"))
    print(f"JARVIS online → http://{host}:{port}/")
    print(f"Webhook     → http://{host}:{port}/webhook/jarvis")
    print(f"Agenda ICS  → http://{host}:{port}/api/calendar.ics")
    app.run(host=host, port=port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
