# Análise do vídeo completo (vTIq4pUR7o0)

Fonte: MP4 local `assets/ref/jarvis_n8n_video/video.mp4` (~57m38s) + transcrição + 173 frames (1/20s).

## Arquitetura (confirmada nos frames)

```
Interface HTML (Cursor)
  → ElevenLabs Conversational Agent (voz + personalidade)
    → Webhook POST { query }
      → N8N: JARVIS (AI Agent)
           ├─ GPT / OpenRouter
           ├─ Simple Memory
           ├─ Tavily + Calculator
           ├─ Email Agent
           ├─ Calendar Agent
           ├─ Contact Agent
           └─ Content Creator Agent
        ← Respond to Webhook
  ← ElevenLabs fala a resposta
```

## Interface (arquivo no Cursor do autor)

| Arquivo | Função |
|---------|--------|
| `index.html` | HUD `hud-container`, painéis, mic |
| `styles.css` | visual + **esconde ElevenLabs** (`display:none`) |
| `script.js` | Espaço + mic → clique no widget |
| `earthhologram.gif` | canto superior esquerdo |
| `hologram.gif` | centro (armadura) |
| `radar.gif` | tracking system |
| `README.md` | instruções |

Textos fixos no HUD: `EARTH N33`, `MOD ACTIVATED`, `TRACKING SYSTEM STATUS ONLINE`, barras `GGUL-054` / `YUGOT/209` / `FALKA7943`, `SISTEMA ATIVO`, mensagem de boot em PT.

## ElevenLabs (passos do vídeo)

1. Agents Platform → Blank agent → Jarvis  
2. Prompt personalidade (sarcasmo / Homem de Ferro)  
3. Função: enviar tudo para tool N8N  
4. LLM rápido, temperature alta  
5. Tool Webhook POST, body `query` (LLM), timeout 120s  
6. Voice cloning Instant + Flash  
7. Advanced duration 1000s  
8. Widget embed → colar no HTML; CSS esconde popup  

## N8N (5 workflows)

1. Master: Webhook → JARVIS → Respond  
2. Email (Gmail tools)  
3. Calendar (Google Calendar)  
4. Contacts (Airtable)  
5. Content Creator (Tavily HTTP)  

Especialistas começam com **Execute Workflow Trigger**; sucesso/erro via Edit Fields `response`.

## O que já está em `jarvis/`

- Interface recriada no layout do vídeo (`interface/`)
- Prompts ElevenLabs (`elevenlabs/`)
- 5 JSONs N8N (`n8n/`)
- GIFs `earthhologram.gif`, `hologram.gif`, `radar.gif`

## O que só você consegue completar (contas)

- Conta ElevenLabs + `agent-id` no HTML  
- Instância N8N + credenciais Gmail / Calendar / Airtable / LLM / Tavily  
- Colar URL do webhook na tool do agente  

Os templates oficiais do autor estão na Skool gratuita; estes arquivos recriam a mesma receita do vídeo para importar e ligar.
