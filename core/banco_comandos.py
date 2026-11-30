"""Banco local dos comandos que existem no computador e na TV box.

A consulta fica na memória, gravada em SQLite, para a Viviane decidir na hora
e perguntar o aparelho sem chamar o modelo.
"""

from __future__ import annotations

import re
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path

from core.settings import settings
from core.skills.tvbox import _contem, _sem_acento, _vezes

# Frases sem acento. As mais longas ganham na hora de casar.
_GRUPOS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "volume_max": ("volume_max", "aumentar volume", (
        "volume no maximo", "volume maximo", "som no maximo", "som no talo",
    )),
    "volume_min": ("volume_min", "diminuir volume", (
        "volume no minimo", "volume minimo", "som no minimo",
    )),
    "volume_mais": ("volume_mais", "aumentar volume", (
        "aumentar o volume", "aumenta o volume", "aumenta volume", "aumentar volume",
        "sobe o volume", "subir o volume", "subir volume", "aumentar o som",
        "aumenta o som", "sobe o som", "som mais alto", "deixa mais alto", "volume mais",
    )),
    "volume_menos": ("volume_menos", "diminuir volume", (
        "diminuir o volume", "diminui o volume", "diminuir volume", "diminui volume",
        "abaixa o volume", "abaixar o volume", "abaixar volume", "diminuir o som",
        "diminui o som", "abaixa o som", "som mais baixo", "deixa mais baixo", "volume menos",
    )),
    "ativar_som": ("ativar_som", "ativar som", (
        "ativar o som", "desmutar", "tirar do mudo", "ativa o som", "liga o som",
    )),
    "mudo": ("mudo", "mutar", (
        "sem som", "silenciar", "mutar", "tira o som", "mudo", "muta", "mute",
    )),
    "sair_cheia": ("minimizar", "sair tela cheia", (
        "sair da tela cheia", "sai da tela cheia", "tira a tela cheia", "tirar a tela cheia",
    )),
    "minimizar": ("minimizar", "minimizar janela", (
        "minimizar a tela", "minimiza a tela", "minimizar o video", "minimiza o video",
        "reduz a tela", "reduzir a tela",
    )),
    "maximizar": ("expandir", "maximizar janela", (
        "maximizar a tela", "maximiza a tela", "maximize a tela",
    )),
    "tela_cheia": ("expandir", "tela cheia", (
        "colocar em tela cheia", "modo tela cheia", "tela cheia", "expandir",
    )),
    "retroceder": ("retroceder", "anterior", (
        "voltar rapido", "retroceder", "rebobinar", "volta o video", "volta um pouco",
    )),
    "adiantar": ("adiantar", "proxima", (
        "avancar rapido", "adiantar", "adianta o video", "pula para frente",
    )),
    "proximo": ("proximo", "proxima", (
        "proximo video", "proxima video", "proximo", "proxima",
    )),
    "anterior": ("anterior", "anterior", (
        "video anterior", "anterior",
    )),
    "avancar": ("avancar", "proxima", (
        "passa pra frente", "ir para frente", "avancar", "avanca",
    )),
    "voltar": ("voltar", "anterior", (
        "volta atras", "voltar", "volta",
    )),
    "recarregar": ("recarregar", "atualizar pagina", (
        "atualizar a pagina", "atualiza a pagina", "recarrega a pagina", "recarregar",
    )),
    "zoom_mais": ("zoom_mais", "aumentar zoom", (
        "aumentar o zoom", "aproxima o zoom", "zoom mais",
    )),
    "zoom_menos": ("zoom_menos", "diminuir zoom", (
        "diminuir o zoom", "afasta o zoom", "zoom menos",
    )),
    "play": ("play", "pausar", (
        "deu play", "da play", "dar play", "desplay", "pausar", "pausa", "pause", "play",
    )),
}

_MARCA_TV = ("tv box", "tvbox", " na tv", " da tv", " a tv", "na caixa", "rpc")
_MARCA_PC = (
    "computador", "no pc", "do pc", "neste pc", "deste pc", "janela",
    "lixeira", "spotify", "musica", "faixa",
)
_SO_TV = ("youtube", "netflix", "kodi", "stonetv", "scroll", "rolar", "canal", "brave")
_ESCOLHA_TV = {
    "tv", "na tv", "a tv", "tv box", "na tv box", "na caixa", "caixa",
    "aparelho", "televisao", "na televisao",
}
_ESCOLHA_PC = {
    "pc", "no pc", "o pc", "computador", "no computador", "o computador",
    "neste pc", "neste computador", "neste computador aqui",
}
_ESCOLHA_AMBOS = {"os dois", "nos dois", "em ambos", "nos dois aparelhos", "pc e tv", "tv e pc"}

_lock = threading.Lock()


@dataclass(frozen=True)
class Plano:
    grupo: str
    tv_acao: str
    pc_acao: str
    vezes: int = 1
    comando: str = ""

    @property
    def tv_params(self) -> dict:
        params = {"acao": self.tv_acao}
        if self.vezes > 1:
            params["vezes"] = self.vezes
        return params


class BancoComandos:
    def __init__(self, pasta: Path | None = None) -> None:
        destino = Path(pasta) if pasta is not None else Path(settings.data_dir)
        destino.mkdir(parents=True, exist_ok=True)
        self.arquivo = destino / "comandos.db"
        self._itens: list[tuple[str, str, str, str]] = []
        self._carregar()

    def _carregar(self) -> None:
        linhas = []
        for grupo, (tv_acao, pc_acao, frases) in _GRUPOS.items():
            for frase in frases:
                linhas.append((_sem_acento(frase), grupo, tv_acao, pc_acao))
        with _lock, sqlite3.connect(self.arquivo) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS comandos (
                    frase TEXT PRIMARY KEY,
                    grupo TEXT NOT NULL,
                    tv_acao TEXT NOT NULL,
                    pc_acao TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_comandos_grupo ON comandos(grupo)")
            conn.executemany("INSERT OR REPLACE INTO comandos VALUES (?, ?, ?, ?)", linhas)
            gravados = conn.execute(
                "SELECT frase, grupo, tv_acao, pc_acao FROM comandos"
            ).fetchall()
        self._itens = sorted(gravados, key=lambda item: len(item[0]), reverse=True)

    def decidir(self, texto: str) -> Plano | None:
        """Plano para perguntar o aparelho. None se a frase já escolheu, ou é só de um lado."""
        c = _sem_acento(texto)
        if self._ja_escolheu(c) or self._so_de_um_lado(c):
            return None
        for frase, grupo, tv_acao, pc_acao in self._itens:
            if _contem(c, frase):
                return Plano(grupo, tv_acao, pc_acao, _vezes(c), texto)
        return None

    def escolha(self, texto: str) -> str | None:
        """'tv', 'pc' ou 'ambos' quando a fala é só a resposta da pergunta."""
        c = _sem_acento(texto).replace("tvbox", "tv box")
        c = " ".join(re.sub(r"[^a-z0-9 ]", " ", c).split())
        c = re.sub(r"\b(?:sim|isso|mesmo|por favor)\b", "", c)
        c = " ".join(c.split())
        c = re.sub(r"^(?:e |eh )", "", c)
        if c in _ESCOLHA_TV:
            return "tv"
        if c in _ESCOLHA_PC:
            return "pc"
        if c in _ESCOLHA_AMBOS:
            return "ambos"
        return None

    def _ja_escolheu(self, texto: str) -> bool:
        if any(marca in texto for marca in _MARCA_TV) or any(marca in texto for marca in _MARCA_PC):
            return True
        return _contem(texto, "tv") or _contem(texto, "pc")

    def _so_de_um_lado(self, texto: str) -> bool:
        if any(marca in texto for marca in _SO_TV):
            return True
        if re_video_na_tela(texto) or play_com_titulo(texto):
            return True
        return False


def play_com_titulo(texto: str) -> bool:
    """'dê play no MW Informática' é um título na TV, não o botão play."""
    return re.search(r"\b(?:play|desplay)\s+(?:no|na|em)\s+[a-z0-9]", texto) is not None


def re_video_na_tela(texto: str) -> bool:
    """'dar play no vídeo' olha a tela da TV. Não é um play genérico."""
    import re

    return bool(
        re.search(r"\b(?:video|filme|episodio)\b", texto)
        and re.search(r"\b(?:play|desplay)\b", texto)
    )


_banco: BancoComandos | None = None


def banco() -> BancoComandos:
    global _banco
    if _banco is None:
        _banco = BancoComandos()
    return _banco
