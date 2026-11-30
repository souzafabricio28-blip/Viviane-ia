"""Guarda o que a pessoa quis e o que a Viviane fez, para a próxima vez sair mais rápido."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from core.settings import settings

_lock = threading.Lock()


class Aprendizagem:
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
                CREATE TABLE IF NOT EXISTS pensamento (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    frase TEXT NOT NULL,
                    ato TEXT NOT NULL,
                    objetivo TEXT NOT NULL,
                    bloco TEXT NOT NULL,
                    intent TEXT NOT NULL,
                    resultado TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_pensamento_ato ON pensamento(ato)")
            colunas = {linha[1] for linha in conn.execute("PRAGMA table_info(pensamento)")}
            if "parametros" not in colunas:
                conn.execute("ALTER TABLE pensamento ADD COLUMN parametros TEXT NOT NULL DEFAULT '{}'")

    def armar_substituicao(self) -> None:
        self._substituir = True

    def cancelar_substituicao(self) -> None:
        self._substituir = False

    def gravar(
        self,
        frase: str,
        ato: str,
        objetivo: str,
        bloco: str,
        intent: str,
        resultado: str,
        parametros: dict | None = None,
        *,
        substituir: bool = False,
    ) -> None:
        valores = (
            frase[:400],
            ato,
            objetivo[:160],
            bloco,
            intent,
            (resultado or "")[:240],
            json.dumps(parametros or {}, ensure_ascii=False),
        )
        trocar = substituir or self._substituir
        if trocar:
            self._substituir = False
        with _lock, sqlite3.connect(self.arquivo) as conn:
            if trocar:
                ultimo = conn.execute("SELECT id FROM pensamento ORDER BY id DESC LIMIT 1").fetchone()
                if ultimo:
                    conn.execute(
                        """
                        UPDATE pensamento
                        SET frase=?, ato=?, objetivo=?, bloco=?, intent=?, resultado=?, parametros=?
                        WHERE id=?
                        """,
                        (*valores, ultimo[0]),
                    )
                    return
            conn.execute(
                """
                INSERT INTO pensamento (frase, ato, objetivo, bloco, intent, resultado, parametros)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                valores,
            )

    def invalidar_ultimo(self) -> None:
        with _lock, sqlite3.connect(self.arquivo) as conn:
            ultimo = conn.execute("SELECT id FROM pensamento ORDER BY id DESC LIMIT 1").fetchone()
            if not ultimo:
                return
            conn.execute(
                "UPDATE pensamento SET intent='nao_entendi', parametros='{}' WHERE id=?",
                (ultimo[0],),
            )

    def apagar_frase(self, frase: str) -> None:
        from core.blocos.banco import _chave

        alvo = _chave(frase)
        if not alvo:
            return
        with _lock, sqlite3.connect(self.arquivo) as conn:
            linhas = conn.execute("SELECT id, frase FROM pensamento").fetchall()
            ids = [linha[0] for linha in linhas if _chave(linha[1]) == alvo]
            for item in ids:
                conn.execute("DELETE FROM pensamento WHERE id=?", (item,))

    def parecido(self, frase: str) -> dict | None:
        """A última frase bem parecida que já virou ação de verdade."""
        tokens = _tokens(frase)
        if len(tokens) < 2:
            return None
        with _lock, sqlite3.connect(self.arquivo) as conn:
            linhas = conn.execute(
                """
                SELECT frase, ato, bloco, intent, COALESCE(parametros, '{}'), resultado
                FROM pensamento
                WHERE intent NOT IN ('nao_entendi', '')
                ORDER BY id DESC LIMIT 40
                """
            ).fetchall()
        melhor = None
        nota = 0.0
        for antiga, ato, bloco, intent, parametros, resultado in linhas:
            outros = _tokens(antiga)
            comum = tokens & outros
            if len(comum) < 2:
                continue
            cobertura = len(comum) / max(1, min(len(tokens), len(outros)))
            if intent == "conversa" and cobertura < 0.6:
                continue
            if cobertura > nota:
                nota = cobertura
                try:
                    dados = json.loads(parametros or "{}")
                except json.JSONDecodeError:
                    dados = {}
                melhor = {
                    "ato": ato,
                    "bloco": bloco,
                    "intent": intent,
                    "frase": antiga,
                    "resultado": resultado or "",
                    "parametros": dados if isinstance(dados, dict) else {},
                }
        return melhor


def _tokens(texto: str) -> set[str]:
    return {p for p in texto.lower().split() if len(p) > 3}


_aprendiz: Aprendizagem | None = None


def aprendiz() -> Aprendizagem:
    global _aprendiz
    if _aprendiz is None:
        _aprendiz = Aprendizagem()
    return _aprendiz
