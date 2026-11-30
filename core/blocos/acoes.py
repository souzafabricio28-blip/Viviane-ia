"""Ações que mexem no computador, na TV box ou na rede."""

from __future__ import annotations

from core.actions.dispatch import dispatch


def executar(intent: str, ctx) -> str | None:
    if intent in ("conversa", "nao_entendi", ""):
        return None
    return dispatch(intent, ctx)
