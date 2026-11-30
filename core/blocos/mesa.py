"""A mesa em que os blocos se encontram.

Ações anota a Casa. Humano e busca leem a mesma Casa
antes de chamar o modelo. Uma frase pode pedir dois cômodos.
"""

from __future__ import annotations

import re

from core.skills.casa import falar_agora, falar_aparelho, falar_som
from core.skills.tvbox import _sem_acento

_PERGUNTA = re.compile(r"\b(?:qual|quais|quanto|como|cad[eê])\b|\bo que\b|\bque canal\b")


def _salas(texto: str) -> list[str]:
    c = _sem_acento(texto)
    if not _PERGUNTA.search(c) and "casa" not in c.split():
        return []
    if re.search(r"\b(?:volume|som)\b", c) and re.search(r"\d", c):
        return []
    if re.search(r"\bcasa\b", c):
        return ["agora", "som", "aparelho"]
    salas: list[str] = []
    if re.search(r"\b(?:canal|passando|na tela)\b", c):
        salas.append("agora")
    if re.search(r"\b(?:volume|som)\b", c):
        salas.append("som")
    if re.search(r"\b(?:imagem|apagad\w*|acesa|horario|agend\w*)\b", c):
        salas.append("aparelho")
    return salas


def _dito(sala: str) -> str:
    if sala == "agora":
        return falar_agora()
    if sala == "som":
        return falar_som()
    if sala == "aparelho":
        return falar_aparelho()
    return ""


def resposta_pronta(texto: str) -> str:
    """Junta o que os outros blocos já anotaram. Vazio se a Casa ainda não souber."""
    salas = _salas(texto)
    if not salas:
        return ""
    frases: list[str] = []
    for sala in salas:
        dito = _dito(sala)
        if dito:
            frases.append(dito)
        elif len(salas) > 1 and sala == "agora":
            frases.append("Ainda não anotei o que está na tela.")
    if len(salas) == 1 and not frases:
        return ""
    return " ".join(frases)


def contexto() -> str:
    """Uma linha para o bloco de conversa saber o que a ação acabou de fazer."""
    partes = [falar_agora(), falar_som(), falar_aparelho()]
    return " ".join(parte for parte in partes if parte)
