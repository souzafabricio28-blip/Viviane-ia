# J.A.R.V.I.S. — igual ao vídeo (N8N + ElevenLabs + Interface)

Recriação do sistema do vídeo  
[Como construí o JARVIS do Homem de Ferro no N8N](https://www.youtube.com/watch?v=vTIq4pUR7o0)

## Uso imediato (já construído)

```bat
jarvis\iniciar_jarvis.bat
```

Abre `http://127.0.0.1:8765/`

- **Espaço** ou microfone → fala (Chrome/Edge)
- **/** → digitar comando
- Núcleo local = mesmo papel do N8N (agenda, contatos, e-mail/rascunhos, pesquisa, conteúdo, calculadora)
- Voz de resposta = mesma da Viviane (`TTS_VOICE` / `pt-BR-FranciscaNeural`)
- Usa o LLM do seu `.env` (`OPENAI_BASE_URL`)

```
Voz (Espaço / mic)
   → Interface HTML
      → POST /api/jarvis { "query": "..." }
         → agent.py (tools)
      ← resposta
   ← /api/tts (fala)
```

### Modo vídeo original (opcional)

```
Voz (Espaço / reator)
   → ElevenLabs Agent (personalidade + voz clonada)
      → Webhook POST { "query": "..." }
         → N8N JARVIS Master  (ou este server em /webhook/jarvis)
            → Email / Calendar / Contacts / Content (+ Tavily / Calculator)
         ← Respond to Webhook
      ← ElevenLabs fala a resposta
```

## Pasta

```
jarvis/
  interface/          ← HUD web (HTML/CSS/JS + hologramas)
  elevenlabs/         ← prompt + config da tool webhook
  n8n/                ← 5 workflows para importar
  README.md
```

---

## 1) Interface (Cursor / HTML)

1. Abra `interface/index.html` no navegador **ou** sirva a pasta:
   ```bash
   cd jarvis/interface
   python -m http.server 8080
   ```
   Acesse `http://localhost:8080`
2. Hologramas = imagens/GIF (como no vídeo — não “desenhados” no código).
3. **Espaço** ou clique no **Arc Reactor** = ativa o microfone do widget ElevenLabs (escondido no CSS).

---

## 2) ElevenLabs Agents

Siga `elevenlabs/tool_webhook.md` e cole o prompt de `elevenlabs/agent_prompt.txt`.

Resumo:
1. Agents Platform → **Blank agent** → nome `Jarvis`
2. Idioma: Português  
3. Cole o system prompt  
4. Função primária: enviar tudo para a tool N8N  
5. LLM rápido (ex.: GPT-4o), temperature alta (~0.7–1.0)  
6. Tool **Webhook** POST → URL do N8N, body `query` (LLM)  
7. Voice: Instant Voice Cloning (10–40s do Jarvis) + Flash  
8. Advanced: max duration `1000`  
9. Widget → copie o embed → troque `SEU_AGENT_ID_AQUI` em `interface/index.html`

---

## 3) N8N — importar os 5 workflows

Ordem sugerida:

1. `n8n/02_email_agent.json`
2. `n8n/03_calendar_agent.json`
3. `n8n/04_contact_agent.json`
4. `n8n/05_content_creator_agent.json`
5. `n8n/01_jarvis_master.json`

Em cada um: **⋯ → Import from File**.

### Credenciais (nodes vermelhos)

| Serviço | Onde |
|---------|------|
| OpenRouter (ou OpenAI) | Chat Model de todos os agents |
| Gmail OAuth2 | Email Agent |
| Google Calendar OAuth2 | Calendar Agent |
| Airtable Token | Contact Agent (base + tabela Contatos) |
| `TAVILY_API_KEY` | variável de ambiente do N8N (HTTP tool) |

### Ligar especialistas no Master

No workflow **JARVIS Master**, em cada tool `emailAgent` / `calendarAgent` / `contactAgent` / `contentCreatorAgent`, selecione o workflow correspondente na lista.

### Webhook

1. Abra o node **Webhook** do Master  
2. Copie **Test URL** (enquanto testa com *Execute workflow*) ou **Production URL** (workflow Active)  
3. Cole na tool Webhook do ElevenLabs  
4. Não mude o `path` (`jarvis`) sem atualizar o ElevenLabs  

Timezone dos workflows: `America/Sao_Paulo` (evite o bug de fuso do vídeo).

### Airtable (contatos)

Crie uma base com tabela tipo:

| Name | Email | Phone |
|------|-------|-------|
| Barney Stinson | barney@example.com | |
| Gabriel | gabriel@example.com | |

---

## 4) Teste rápido (como no vídeo)

1. N8N Master em Execute (test) **ou** Active  
2. Abra a interface → Espaço → fale  
3. Exemplos:
   - “Agende amanhã às 15h com Barney Stinson”
   - “Envie e-mail de confirmação para o Barney”
   - “Mude o evento das 15h para as 17h”
   - “Marque o último e-mail do Julio Cesar como prioridade”
   - “Crie um post curto sobre X e salve rascunho para Gabriel”

---

## 5) Observações

- Timeout da tool ElevenLabs: máx. **120s**  
- Especialistas usam **Continue on fail → Error Response** para não travar o Master  
- Templates oficiais do autor ficam na Skool [comunidade.lucrarcomia.com](https://comunidade.lucrarcomia.com) — estes arquivos recriam a mesma arquitetura do vídeo para você importar já
