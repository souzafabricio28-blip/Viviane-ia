"""Como uma pessoa lê a frase antes de fazer qualquer coisa."""

from __future__ import annotations

import re
from dataclasses import dataclass

_PEDIDO = re.compile(
    r"\b(?:abre|abrir|abra|feche|fechar|liga|ligue|desliga|desligue|"
    r"play|pausa|pausar|busca|busque|buscar|pesquisa|pesquise|pesquisar|"
    r"baixa|baixe|baixar|rola|role|rolar|executa|execute|aumenta|diminui|"
    r"coloca|poe|bota|toca|tocar|imprime|salva|muta|muda|mute|mutar|mudo|"
    r"silenciar|volume|cadastr\w*|gravar|registrar)\b",
    re.IGNORECASE,
)
_PERGUNTA = re.compile(
    r"\b(?:o que|qual|quais|como|por que|quem|quando|me conta|me conte|"
    r"historia|história|cade|cadê)\b|\?",
    re.IGNORECASE,
)
_FALA_SOLTA = re.compile(
    r"\b(?:rapaziada|né|ne|eu vou|vamos|olha|aqui|tipo|mano|galera)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Leitura:
    ato: str  # pedido, pergunta, narracao, correcao
    objetivo: str


def ler_frase(texto: str) -> Leitura:
    """O que a pessoa quer no fim, não a sequência de palavras."""
    frase = " ".join((texto or "").split())
    baixo = frase.lower()
    if baixo.startswith("não") or baixo.startswith("nao") or " errou" in f" {baixo}":
        return Leitura("correcao", "ajustar o que acabou de acontecer")
    from core.skills.catalogo_tv import entender_canal, entender_favorito

    if entender_favorito(frase) or entender_canal(frase):
        return Leitura("pedido", "abrir um canal da tv")
    from core.skills.tvbox import interpretar_tvbox

    acao_tv = str((interpretar_tvbox(frase) or {}).get("parametros", {}).get("acao") or "")
    if acao_tv and acao_tv not in ("status", "conectado", "ok", "home", "voltar", "menu"):
        return Leitura("pedido", "comandar a tv")
    if _PEDIDO.search(baixo):
        return Leitura("pedido", "fazer uma coisa agora")
    if _PERGUNTA.search(baixo):
        return Leitura("pergunta", "entender ou ouvir uma resposta")
    palavras = baixo.split()
    if len(palavras) >= 18 or (len(palavras) >= 10 and _FALA_SOLTA.search(baixo)):
        return Leitura("narracao", "está falando alto, sem pedir tarefa")
    if len(palavras) <= 2:
        return Leitura("narracao", "ruído ou reação curta")
    return Leitura("pergunta", "quer uma resposta curta")


def resto_da_correcao(texto: str) -> str:
    """Tira o 'não' e devolve o comando novo. Vazio se a pessoa só recusou."""
    t = " ".join((texto or "").split())
    t = re.sub(r"^(?:não|nao)\b[\s,.:;-]*", "", t, flags=re.IGNORECASE)
    t = re.sub(
        r"^(?:era isso|errou|errado|errado isso)\b[\s,.:;-]*",
        "",
        t,
        flags=re.IGNORECASE,
    )
    t = re.sub(r"^(?:eu queria|queria|quero|era|é|eh)\b[\s,.:;-]*", "", t, flags=re.IGNORECASE)
    return t.strip()


def resposta_de_quem_ouve(leitura: Leitura) -> str:
    """Quando não há tarefa, a resposta é de quem está junto, não de um robô."""
    if leitura.ato == "narracao":
        return "Tô aqui. Quando quiser que eu faça algo, é só dizer."
    if leitura.ato == "correcao":
        return "Certo. Me diz de novo como você quer."
    return ""
