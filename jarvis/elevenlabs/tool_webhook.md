# Ferramenta custom (Webhook → N8N)

No ElevenLabs → Agents → seu agente **Jarvis** → aba **Agent** → **Tools** → **Add tool** → **Webhook**.

## Campos

| Campo | Valor |
|--------|--------|
| Name | `n8n` (ou `jarvis_n8n`) |
| Description | `Send all user requests to this tool and wait for the response.` |
| Method | `POST` |
| URL | Cole a **Test URL** do node Webhook do workflow master no N8N (ou Production URL se o workflow estiver Active) |
| Response timeout | `120` segundos (máximo) |
| Headers / Auth | vazio |

## Body (parâmetro)

Adicione um parâmetro no body:

| Campo | Valor |
|--------|--------|
| Identifier | `query` |
| Type | `string` |
| Value source | **LLM** (definido pelo modelo) |
| Description | `request made by the user` / `solicitação feita pelo usuário` |

Isso gera um POST assim:

```json
{ "query": "marque reunião amanhã às 15h com Barney Stinson" }
```

## Voz (aba Voice)

1. **Voices** → Instant Voice Cloning → grave ~10–40s de falas do Jarvis (filmes) e selecione a voz.
2. Marque **Flash** (resposta rápida para diálogo).
3. Idioma do agente: **Portuguese**.

## Advanced

- Maximum conversation duration: `1000` segundos.

## Widget

1. Aba **Widget** → tamanho menor/compacto.
2. Copie o **embed code**.
3. Em `interface/index.html`, substitua `SEU_AGENT_ID_AQUI` pelo `agent-id` do embed.
4. O CSS já esconde o widget; Espaço / botão do reator aciona o clique.

## LLM sugerido (como no vídeo)

- Modelo: GPT-4o (ou equivalente rápido)
- Reasoning: mínimo (resposta rápida)
- Temperature: ~0.7–1.0 (sarcasmo / criatividade)
