"""Ponte única: HUD JARVIS → cérebro Viviane (TV box, PC, skills…)."""
from __future__ import annotations

import logging
import sys
import threading
from pathlib import Path

_PROJECT = Path(__file__).resolve().parent.parent
if str(_PROJECT) not in sys.path:
    sys.path.insert(0, str(_PROJECT))

log = logging.getLogger("Viviane.JARVIS")

_assistente = None
_lock = threading.Lock()


def get_assistente():
    """Uma única instância Viviane em modo web (a fala fica a cargo do HUD)."""
    global _assistente
    with _lock:
        if _assistente is None:
            from core.assistant import Assistente

            _assistente = Assistente(modo_web=True, usar_wake_word=False)
            log.info("Cérebro Viviane ligado ao HUD JARVIS (TV box inclusa)")
        return _assistente


def executar(comando: str) -> str:
    cmd = (comando or "").strip()
    if not cmd:
        return ""
    return get_assistente().executar_comando(cmd, falar_resposta=False) or ""
