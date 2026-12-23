# Checklist 100% — JARVIS do vídeo

## Já pronto neste PC (sem contas extras)

| Item do vídeo | Status |
|---|---|
| Interface HUD (Terra / holograma / radar / mic / Espaço) | OK |
| Personalidade Jarvis + LLM | OK (seu `OPENAI_BASE_URL`) |
| Agente master + tools (email, agenda, contatos, conteúdo, calc, search) | OK (`agent.py`) |
| Webhook `{ "query" }` | OK `/webhook/jarvis` |
| Voz contínua (Espaço) + TTS | OK (sessão local) |
| Contatos / agenda / rascunhos | OK em `jarvis/data/` |
| Export agenda ICS (Outlook/Google) | OK `/api/calendar.ics` |
| Templates N8N 5 agentes + proxy | OK em `jarvis/n8n/` |
| cloudflared instalado (túnel) | OK |
| Script cria agente ElevenLabs | OK `setup_elevenlabs.py` |

## Para fechar o último 5% (contas suas — 2 minutos)

1. Crie chave em https://elevenlabs.io/app/settings/api-keys  
2. No `.env`:
   ```
   ELEVENLABS_API_KEY=sua_chave
   ```
3. Rode `iniciar_jarvis.bat` → copie a URL `https://….trycloudflare.com` da janela do túnel  
4. No `.env`:
   ```
   JARVIS_PUBLIC_URL=https://….trycloudflare.com
   ```
5. `python setup_elevenlabs.py` → grava o `agent-id` no HTML  
6. (Opcional) Clone a voz do Jarvis no painel ElevenLabs e coloque `ELEVENLABS_VOICE_ID`  
7. (Opcional) Importe `jarvis/n8n/*.json` no seu N8N e ligue Gmail/Calendar OAuth reais  

Sem a chave ElevenLabs, o sistema **já opera 100% em modo local** (mesmas ações do vídeo).
