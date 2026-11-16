"""Ponte entre a Viviane e o Cursor neste computador.

Ela grava o comando em data/ponte/pedido.json e espera a ação em resposta.json.
Quem analisa devolve intent e parametros. Ela só executa intent que já existe.
"""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

from core.routing.intents import intent_valido
from core.settings import settings


def _pasta(pasta: Path | None = None) -> Path:
    destino = Path(pasta) if pasta is not None else Path(settings.data_dir) / "ponte"
    destino.mkdir(parents=True, exist_ok=True)
    return destino


def pedir_analise(
    comando: str,
    *,
    pasta: Path | None = None,
    timeout: float = 50,
    esperar=time.sleep,
) -> dict | None:
    """Espera a ação de volta. None se ninguém responder a tempo."""
    destino = _pasta(pasta)
    pedido = destino / "pedido.json"
    resposta = destino / "resposta.json"
    if resposta.exists():
        resposta.unlink()
    ident = uuid.uuid4().hex
    pedido.write_text(
        json.dumps(
            {"id": ident, "comando": comando, "status": "aguardando"},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    limite = time.time() + timeout
    while time.time() < limite:
        if resposta.exists():
            try:
                dados = json.loads(resposta.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                esperar(0.4)
                continue
            if str(dados.get("id")) != ident:
                esperar(0.4)
                continue
            intent = str(dados.get("intent", ""))
            if not intent_valido(intent) or intent == "nao_entendi":
                return None
            return {"intent": intent, "parametros": dados.get("parametros") or {}}
        esperar(0.4)
    return None
