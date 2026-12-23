# Viviane + JARVIS = um projeto

| Camada | O quê |
|--------|--------|
| **HUD** | Interface Iron Man em `jarvis/interface/` |
| **Cérebro** | Viviane (`core/`) — TV box, PC, clima, apps… |
| **Extras do vídeo** | Agenda/contatos/e-mail locais em `jarvis/agent.py` |
| **Voz** | Mesma da Viviane (`pt-BR-FranciscaNeural`) |

## Como abrir

```bat
iniciar_unificado.bat
```
ou `run_viviane.bat` (agora aponta para o unificado).

HUD: http://127.0.0.1:8765/

- **Espaço** = voz  
- **/** = digitar  
- Ex.: “status da tv”, “abre o youtube na tv”, “qual o email do Gabriel”

Janela desktop antiga: `viviane.pyw` (opcional).
