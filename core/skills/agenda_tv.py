"""Horário marcado para apagar ou desligar a TV box.

O arquivo guarda o instante. Se a Viviane reiniciar antes da hora, o pedido continua valendo.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta
from pathlib import Path

from core.settings import settings

_lock = threading.Lock()


def _arquivo() -> Path:
    pasta = Path(settings.data_dir) / "tvbox"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta / "agenda.json"


def _ler() -> list[dict]:
    caminho = _arquivo()
    if not caminho.exists():
        return []
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    itens = dados.get("itens") if isinstance(dados, dict) else None
    return [item for item in itens or [] if isinstance(item, dict)]


def _gravar(itens: list[dict]) -> None:
    _arquivo().write_text(
        json.dumps({"itens": itens}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def marcar(acao: str, minutos: int, *, agora: datetime | None = None) -> str:
    """Substitui um horário igual. A ação é 'apagar' ou 'desligar'."""
    acao = acao if acao in ("apagar", "desligar") else "apagar"
    minutos = max(1, min(24 * 60, int(minutos)))
    quando = (agora or datetime.now()) + timedelta(minutes=minutos)
    with _lock:
        itens = [item for item in _ler() if item.get("acao") != acao]
        itens.append({
            "acao": acao,
            "quando": quando.isoformat(timespec="seconds"),
            "minutos": minutos,
        })
        _gravar(itens)
    hora = quando.strftime("%H:%M")
    if acao == "desligar":
        return (
            f"Marcado. Às {hora} eu desligo a TV box de vez. "
            "Por essa rede não consigo ligar de novo."
        )
    return (
        f"Marcado. Às {hora} eu apago a imagem da TV. "
        "A caixa continua ligada na rede."
    )


def cancelar() -> str:
    with _lock:
        tinha = bool(_ler())
        _gravar([])
    if tinha:
        return "Cancelei o horário de desligar a TV."
    return "Não tinha horário marcado para a TV."


def vencer(*, agora: datetime | None = None) -> list[dict]:
    """Devolve o que já chegou na hora e tira da lista."""
    instante = agora or datetime.now()
    with _lock:
        prontos = []
        restantes = []
        for item in _ler():
            try:
                hora = datetime.fromisoformat(str(item.get("quando") or ""))
            except ValueError:
                continue
            if hora <= instante:
                prontos.append(item)
            else:
                restantes.append(item)
        if len(restantes) != len(_ler()) or prontos:
            _gravar(restantes)
        return prontos
