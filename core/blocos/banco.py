"""Banco de informações: o que ela já executou ou já descobriu.

Na próxima frase igual, a ação sai daqui. Uma busca igual devolve o que já estava guardado.
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import unicodedata
from datetime import datetime
from pathlib import Path

from core.settings import settings

_lock = threading.Lock()
_SOLTA = frozenset({
    "de", "novo", "outra", "vez", "por", "favor", "agora", "pra", "mim",
    "ai", "novamente", "ja", "entao", "voce", "vc", "viviane", "porfavor",
})


def _chave(texto: str) -> str:
    s = unicodedata.normalize("NFD", (texto or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return " ".join(s.split())


def _nucleo(texto: str) -> str:
    partes = []
    for parte in _chave(texto).split():
        if parte.isdigit() or (parte not in _SOLTA and len(parte) > 2):
            partes.append(parte)
    return " ".join(partes)


def pede_fresco(texto: str) -> bool:
    """'de novo' e 'atualiza' não usam o que já estava guardado."""
    c = _chave(texto)
    return any(p in c for p in ("de novo", "outra vez", "novamente", "atualiza", "atualizar"))


def _params(texto: str) -> dict:
    try:
        dados = json.loads(texto or "{}")
    except json.JSONDecodeError:
        return {}
    return dados if isinstance(dados, dict) else {}


class Banco:
    def __init__(self, pasta: Path | None = None) -> None:
        destino = Path(pasta) if pasta is not None else Path(settings.data_dir)
        destino.mkdir(parents=True, exist_ok=True)
        self.arquivo = destino / "blocos.db"
        self._substituir = False
        self._abrir()

    def _abrir(self) -> None:
        with _lock, sqlite3.connect(self.arquivo) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS informacao (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chave TEXT NOT NULL UNIQUE,
                    frase TEXT NOT NULL,
                    tipo TEXT NOT NULL,
                    bloco TEXT NOT NULL,
                    intent TEXT NOT NULL,
                    parametros TEXT NOT NULL,
                    conteudo TEXT NOT NULL,
                    atualizado TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_informacao_tipo ON informacao(tipo)")

    def armar_substituicao(self) -> None:
        self._substituir = True

    def cancelar_substituicao(self) -> None:
        self._substituir = False

    def guardar(
        self,
        frase: str,
        tipo: str,
        bloco: str,
        intent: str,
        parametros: dict | None,
        conteudo: str,
        *,
        substituir: bool = False,
    ) -> None:
        chave = _chave(frase)
        if not chave:
            return
        agora = datetime.now().isoformat(timespec="seconds")
        valores = (
            chave,
            frase[:400],
            tipo,
            bloco,
            intent,
            json.dumps(parametros or {}, ensure_ascii=False),
            (conteudo or "")[:800],
            agora,
        )
        trocar = substituir or self._substituir
        if trocar:
            self._substituir = False
        with _lock, sqlite3.connect(self.arquivo) as conn:
            if trocar:
                ultimo = conn.execute("SELECT id FROM informacao ORDER BY id DESC LIMIT 1").fetchone()
                if ultimo:
                    conn.execute(
                        "DELETE FROM informacao WHERE chave=? AND id!=?",
                        (chave, ultimo[0]),
                    )
                    conn.execute(
                        """
                        UPDATE informacao
                        SET chave=?, frase=?, tipo=?, bloco=?, intent=?, parametros=?, conteudo=?, atualizado=?
                        WHERE id=?
                        """,
                        (*valores, ultimo[0]),
                    )
                    return
            conn.execute(
                """
                INSERT INTO informacao
                    (chave, frase, tipo, bloco, intent, parametros, conteudo, atualizado)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(chave) DO UPDATE SET
                    frase=excluded.frase,
                    tipo=excluded.tipo,
                    bloco=excluded.bloco,
                    intent=excluded.intent,
                    parametros=excluded.parametros,
                    conteudo=excluded.conteudo,
                    atualizado=excluded.atualizado
                """,
                valores,
            )

    def invalidar_ultimo(self) -> None:
        with _lock, sqlite3.connect(self.arquivo) as conn:
            ultimo = conn.execute("SELECT id FROM informacao ORDER BY id DESC LIMIT 1").fetchone()
            if not ultimo:
                return
            conn.execute(
                "UPDATE informacao SET tipo='invalido', intent='nao_entendi', conteudo='' WHERE id=?",
                (ultimo[0],),
            )

    def achar(self, frase: str) -> dict | None:
        chave = _chave(frase)
        with _lock, sqlite3.connect(self.arquivo) as conn:
            exato = conn.execute(
                """
                SELECT frase, tipo, bloco, intent, parametros, conteudo
                FROM informacao
                WHERE chave=? AND tipo IN ('acao', 'busca')
                """,
                (chave,),
            ).fetchone()
            if exato:
                return _linha(exato)
            nucleo = _nucleo(frase)
            if len(nucleo.split()) < 2:
                return None
            linhas = conn.execute(
                """
                SELECT frase, tipo, bloco, intent, parametros, conteudo
                FROM informacao
                WHERE tipo IN ('acao', 'busca')
                ORDER BY id DESC LIMIT 200
                """
            ).fetchall()
        for linha in linhas:
            if _nucleo(linha[0]) == nucleo:
                return _linha(linha)
        return None

    def listar(self, limite: int = 40) -> list[dict]:
        with _lock, sqlite3.connect(self.arquivo) as conn:
            linhas = conn.execute(
                """
                SELECT id, frase, tipo, bloco, intent, parametros, conteudo
                FROM informacao
                WHERE tipo IN ('acao', 'busca')
                ORDER BY id DESC
                LIMIT ?
                """,
                (int(limite),),
            ).fetchall()
        return [
            {
                "id": linha[0],
                "frase": linha[1],
                "tipo": linha[2],
                "bloco": linha[3],
                "intent": linha[4],
                "parametros": _params(linha[5]),
                "conteudo": linha[6],
            }
            for linha in linhas
        ]

    def apagar(self, identificador: int) -> str:
        with _lock, sqlite3.connect(self.arquivo) as conn:
            linha = conn.execute(
                "SELECT frase FROM informacao WHERE id=?",
                (int(identificador),),
            ).fetchone()
            if not linha:
                return ""
            conn.execute("DELETE FROM informacao WHERE id=?", (int(identificador),))
        return str(linha[0])

    def ultimo(self) -> dict | None:
        with _lock, sqlite3.connect(self.arquivo) as conn:
            linha = conn.execute(
                """
                SELECT frase, tipo, bloco, intent, parametros, conteudo
                FROM informacao
                WHERE tipo IN ('acao', 'busca')
                ORDER BY id DESC LIMIT 1
                """
            ).fetchone()
        return _linha(linha) if linha else None


def _linha(linha: tuple) -> dict:
    return {
        "frase": linha[0],
        "tipo": linha[1],
        "bloco": linha[2],
        "intent": linha[3],
        "parametros": _params(linha[4]),
        "conteudo": linha[5],
    }


_banco: Banco | None = None


def infos() -> Banco:
    global _banco
    if _banco is None:
        _banco = Banco()
    return _banco
