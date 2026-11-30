"""Busca na memória dela e, se precisar, na internet."""

from __future__ import annotations

from core.skills.saber import saber


def responder(comando: str, conhecimento, cerebro, falar, ctx) -> str:
    if any(p in comando for p in ("pesquise", "pesquisa", "busque", "buscar", "na internet")):
        from core.actions.dispatch import dispatch

        texto = dispatch("buscar_web", ctx)
        if texto:
            return texto
    achado = saber(comando, conhecimento, cerebro, falar)
    return achado or ""
