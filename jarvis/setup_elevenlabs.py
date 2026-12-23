"""
Cria o agente Jarvis no ElevenLabs (como no vídeo) via API.
Requer ELEVENLABS_API_KEY no .env da Viviane.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
load_dotenv(PROJECT / ".env")

API = "https://api.elevenlabs.io/v1"
PROMPT = (ROOT / "elevenlabs" / "agent_prompt.txt").read_text(encoding="utf-8")


def main() -> int:
    key = (os.environ.get("ELEVENLABS_API_KEY") or "").strip()
    if not key:
        print("FALTA: adicione ELEVENLABS_API_KEY=... em C:\\claude.ia\\viviane-ia\\.env")
        print("Crie a chave em: https://elevenlabs.io/app/settings/api-keys")
        return 1

    host = os.environ.get("JARVIS_PUBLIC_URL") or os.environ.get("JARVIS_WEBHOOK_URL") or ""
    if not host:
        # padrão: servidor local (ElevenLabs na nuvem NÃO alcança 127.0.0.1 —
        # use cloudflared / ngrok e coloque a URL em JARVIS_PUBLIC_URL)
        host = "http://127.0.0.1:8765"
        print("AVISO: JARVIS_PUBLIC_URL não definido. Usando", host)
        print("Para o widget na nuvem funcionar, exponha o servidor (cloudflared) e defina JARVIS_PUBLIC_URL.")

    webhook = host.rstrip("/") + "/webhook/jarvis"
    headers = {"xi-api-key": key, "Content-Type": "application/json"}

    payload = {
        "name": "Jarvis",
        "conversation_config": {
            "agent": {
                "language": "pt",
                "first_message": "Sistemas online, senhor. Em que posso ser útil?",
                "prompt": {
                    "prompt": PROMPT,
                    "llm": "gpt-4o",
                    "temperature": 0.8,
                    "tools": [
                        {
                            "type": "webhook",
                            "name": "n8n",
                            "description": "Send all user requests to this tool and wait for the response.",
                            "response_timeout_secs": 120,
                            "api_schema": {
                                "url": webhook,
                                "method": "POST",
                                "request_body_schema": {
                                    "type": "object",
                                    "description": "User request payload",
                                    "properties": {
                                        "query": {
                                            "type": "string",
                                            "description": "request made by the user",
                                        }
                                    },
                                    "required": ["query"],
                                },
                            },
                        }
                    ],
                },
            },
            "tts": {
                # Preferência: voz da Viviane no ElevenLabs (se ELEVENLABS_VOICE_ID estiver no .env).
                # Sem isso, o painel ElevenLabs usa a voz padrão da conta — o modo local
                # continua com TTS_VOICE da Viviane (pt-BR-FranciscaNeural).
                **(
                    {"voice_id": os.environ["ELEVENLABS_VOICE_ID"]}
                    if os.environ.get("ELEVENLABS_VOICE_ID")
                    else {}
                ),
            },
        },
    }

    print("Criando agente Jarvis…")
    r = requests.post(f"{API}/convai/agents/create", headers=headers, json=payload, timeout=60)
    if r.status_code >= 400:
        print("ERRO", r.status_code, r.text[:800])
        return 1

    agent_id = r.json().get("agent_id")
    print("OK agent_id =", agent_id)

    conf = ROOT / "interface" / "elevenlabs_agent.json"
    conf.write_text(json.dumps({"agent_id": agent_id, "webhook": webhook}, indent=2), encoding="utf-8")

    html = ROOT / "interface" / "index.html"
    text = html.read_text(encoding="utf-8")
    text = text.replace("SEU_AGENT_ID_AQUI", agent_id)
    html.write_text(text, encoding="utf-8")
    print("index.html atualizado com agent-id.")
    print("Pronto. Reinicie o JARVIS e use Espaço/mic (modo ElevenLabs).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
