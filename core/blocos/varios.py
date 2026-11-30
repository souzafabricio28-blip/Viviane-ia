"""Uma frase pode trazer mais de um comando: 'canal 20 volume 10'."""

from __future__ import annotations

import re

_CABECA = re.compile(
    r"\b(?:"
    r"desfavoritar|desfavorita|favoritar|favorita|"
    r"stonetv|youtube|netflix|volume|canal|"
    r"silenciar|mutar|mudo|mute|"
    r"pausar|pausa|play|kodi|brave|chrome|"
    r"listar|liste|lista|"
    r"som(?=\s+\d)"
    r")\b"
)
_COLA = {
    "e", "eh", "depois", "ai", "entao", "tambem", "seguida",
    "aumenta", "aumentar", "diminui", "diminuir", "abaixa", "abaixar",
    "baixa", "baixar", "sobe", "subir", "desce", "descer",
    "deixa", "deixe", "coloca", "poe", "bota", "muda", "vai", "ir",
    "abre", "abrir", "abra", "liga", "ligue",
    "o", "a", "os", "as", "no", "na", "em", "para", "pro", "pra",
    "um", "uma", "do", "da", "de", "por", "favor",
}
_VERBO = {
    "aumenta", "aumentar", "diminui", "diminuir", "abaixa", "abaixar",
    "baixa", "baixar", "sobe", "subir", "desce", "descer",
    "deixa", "deixe", "coloca", "poe", "bota", "muda", "vai", "ir",
    "abre", "abrir", "abra", "liga", "ligue",
}
_LIXO = re.compile(r"^(?:e|eh|depois|ai|entao|tambem)\s+")


def _normalizar(texto: str) -> str:
    from core.skills.tvbox import _sem_acento

    frase = _sem_acento((texto or "").lower())
    frase = re.sub(r"[^a-z0-9%]+", " ", frase)
    return " ".join(frase.split())


def _separar_cola(palavras: list[str]) -> tuple[list[str], list[str]]:
    i = len(palavras)
    while i > 1 and palavras[i - 1] in _COLA:
        i -= 1
    return palavras[:i], palavras[i:]


def _comando_tv(parte: str) -> bool:
    """Vale comando mesmo sem a pessoa repetir 'na tv' em cada pedaço."""
    from core.skills.tvbox import interpretar_tvbox

    def real(frase: str) -> bool:
        lido = interpretar_tvbox(frase)
        acao = str((lido or {}).get("parametros", {}).get("acao") or "")
        return acao not in ("", "status", "conectado")

    if real(parte):
        return True
    if "tv" in parte:
        return False
    return real(f"{parte} na tv")


def partir_comandos(texto: str) -> list[str]:
    """Devolve cada comando, na ordem dita. Lista vazia se for um comando só."""
    frase = _normalizar(texto)
    marcas = [achado.start() for achado in _CABECA.finditer(frase)]
    if len(marcas) < 2:
        return []
    cortes = marcas + [len(frase)]
    prefixo = frase[: marcas[0]].split()
    cola_proxima: list[str] = []
    partes: list[str] = []
    for indice, inicio in enumerate(marcas):
        palavras = frase[inicio:cortes[indice + 1]].split()
        if indice == 0 and prefixo:
            palavras = prefixo + palavras
        if cola_proxima:
            palavras = cola_proxima + palavras
            cola_proxima = []
        if indice < len(marcas) - 1:
            corpo, cola = _separar_cola(palavras)
            palavras = corpo or palavras
            if any(palavra in _VERBO for palavra in cola):
                cola_proxima = cola
        parte = " ".join(palavras).strip()
        while _LIXO.match(parte):
            parte = _LIXO.sub("", parte).strip()
        if parte:
            partes.append(parte)
    if len(partes) < 2 or not all(_comando_tv(parte) for parte in partes):
        return []
    return partes
