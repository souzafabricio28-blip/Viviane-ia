"""Pacote JARVIS adaptado para a Viviane.

Inspirado em https://github.com/GauravSingh9356/J.A.R.V.I.S
(Gaurav Singh) — reescrito em português, sem chaves hardcoded,
integrado à arquitetura da Viviane (skills + intents).
"""

from __future__ import annotations

import json
import re
import webbrowser
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import requests

from core.settings import settings

_MEMORIA = Path(__file__).resolve().parents[2] / "data" / "jarvis_lembrar.txt"
_SITE = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "github": "https://github.com",
    "stackoverflow": "https://stackoverflow.com",
    "amazon": "https://www.amazon.com.br",
    "gmail": "https://mail.google.com",
    "maps": "https://www.google.com/maps",
    "netflix": "https://www.netflix.com",
}

_PIADAS = (
    "Por que o computador foi ao médico? Porque estava com um vírus.",
    "O que o zero disse para o oito? Que belo cinto!",
    "Por que a Viviane nunca se perde? Porque tem GPS mental.",
    "Qual o animal mais antigo da internet? O dinossauro do Windows.",
    "Por que o programador saiu de casa? Porque a porta era uma exceção.",
)


def _sem_acento(texto: str) -> str:
    tabela = str.maketrans({
        "á": "a", "à": "a", "â": "a", "ã": "a",
        "é": "e", "ê": "e", "í": "i", "ó": "o", "ô": "o", "õ": "o",
        "ú": "u", "ç": "c",
    })
    return (texto or "").lower().translate(tabela)


def saudacao_jarvis(nome: str = "") -> str:
    """Equivalente ao wishMe() do projeto original."""
    hora = datetime.now().hour
    if hora < 12:
        periodo = "Bom dia"
    elif hora < 18:
        periodo = "Boa tarde"
    else:
        periodo = "Boa noite"
    quem = (nome or getattr(settings, "user_name", "") or "senhor").strip()
    return (
        f"{periodo}, {quem}. Sistemas online. "
        "Sou a Viviane — Virtual Intelligence Voice Interface. "
        "Como posso ajudar?"
    )


def entender(comando: str) -> dict | None:
    """Detecta pedidos no estilo JARVIS. Devolve intent+parametros ou None."""
    c = _sem_acento(comando).strip()
    if not c:
        return None

    # Presença / identidade
    if re.search(r"\b(viviane|jarvis)\b.{0,20}\b(ai|esta ai|esta aii|esta aí|esta la|esta aí)\b", c) or \
       re.search(r"\b(esta ai|esta aí|voce esta ai|você está aí|are you there)\b", c):
        return _ok("presenca")
    if re.search(r"\b(o que (significa|quer dizer)|stands for)\b.{0,30}\b(viviane|jarvis)\b", c) or \
       re.search(r"\b(viviane|jarvis)\b.{0,20}\b(significa|stands for)\b", c):
        return _ok("sigla")
    if re.search(r"\b(quem (te )?(criou|fez|programou)|seu (criador|mestre)|who made you)\b", c):
        return _ok("criador")
    if re.search(r"\b(qual (e|é) o )?seu nome\b|\bcomo voce se chama\b", c):
        return _ok("nome")

    # Piada
    if re.search(r"\b(piada|conte uma piada|me faca rir|me faça rir|joke)\b", c):
        return _ok("piada")

    # CPU / bateria (atalho estilo helpers.cpu)
    if re.search(r"\b(uso (do )?cpu|cpu|processador|bateria do (pc|notebook))\b", c) and \
       not re.search(r"\b(desligar|ligar|abrir)\b", c):
        return _ok("cpu")

    # Lembrar
    m = re.search(
        r"(?:lembre(?:\-se)?(?: que)?|remember that|guarde que|anote que)\s+(.+)",
        c,
    )
    if m and len(m.group(1).strip()) > 2:
        return _ok("lembrar", {"texto": m.group(1).strip()})
    if re.search(r"\b(o que (voce |você )?(lembra|guardou)|do you remember|lembra de alguma coisa)\b", c):
        return _ok("recordar")

    # Wikipedia
    m = re.search(r"\bwikipedia\b\s*(?:sobre\s+)?(.+)", c)
    if m and m.group(1).strip():
        return _ok("wikipedia", {"query": m.group(1).strip()})
    m = re.search(r"\b(pesquise|pesquisa|busque|busca) (?:na |no )?wikipedia\s+(?:sobre\s+)?(.+)", c)
    if m and m.group(2).strip():
        return _ok("wikipedia", {"query": m.group(2).strip()})

    # YouTube search (PC)
    m = re.search(r"\b(?:busca|buscar|pesquise|pesquisa|procure|procurar) (?:no |no)?youtube\s+(.+)", c)
    if m and m.group(1).strip():
        return _ok("youtube", {"query": m.group(1).strip()})
    if re.search(r"\b(abrir|abre|abrir o|abre o) youtube\b", c) and "tv" not in c and "box" not in c:
        return _ok("abrir_site", {"site": "youtube"})

    # Mapas / localização
    m = re.search(r"\b(?:mapa|maps|localizacao|localização|onde fica|mostre|mostra)\b.{0,8}(.+)", c)
    if m and re.search(r"\b(mapa|maps|localizacao|localização|onde fica)\b", c):
        lugar = m.group(1).strip(" ?.")
        lugar = re.sub(r"^(de |do |da |em |no |na )", "", lugar).strip()
        if len(lugar) > 2:
            return _ok("mapa", {"lugar": lugar})

    # Abrir sites comuns
    for nome, _url in _SITE.items():
        if re.search(rf"\b(abrir|abre|abrir o|abre o|abrir a|abre a)\s+{nome}\b", c):
            if nome == "youtube" and ("tv" in c or "box" in c):
                continue
            return _ok("abrir_site", {"site": nome})
        if re.search(rf"\b(abrir|abre)\s+o\s+site\s+(do |da )?{nome}\b", c):
            return _ok("abrir_site", {"site": nome})

    # Busca Google rápida "pesquise X no google"
    m = re.search(r"\b(?:pesquise|pesquisa|busque|busca|procure) (?:no google\s+)?(.+?)(?:\s+no google)?$", c)
    if m and "no google" in c:
        q = m.group(1).strip()
        q = re.sub(r"\s+no google$", "", q).strip()
        if len(q) > 2:
            return _ok("google", {"query": q})

    return None


def _ok(acao: str, params: dict | None = None) -> dict:
    p = {"acao": acao}
    if params:
        p.update(params)
    return {"intent": "jarvis", "parametros": p, "bloco": "acoes"}


def executar(params: dict | None = None, comando: str = "") -> str:
    """Executa a ação JARVIS pedida."""
    params = params or {}
    acao = str(params.get("acao") or "")

    if acao == "presenca":
        nome = getattr(settings, "user_name", "") or "senhor"
        return f"Sim, {nome}. Às suas ordens."
    if acao == "sigla":
        return (
            "V.I.V.I.A.N.E. significa Virtual Intelligence Voice Interface. "
            "No filme, J.A.R.V.I.S. é Just A Rather Very Intelligent System."
        )
    if acao == "criador":
        return "Fui construída por você, aqui neste computador, para ajudar no dia a dia."
    if acao == "nome":
        return "Meu nome é Viviane."
    if acao == "piada":
        import random
        return random.choice(_PIADAS)
    if acao == "cpu":
        return _cpu()
    if acao == "lembrar":
        return _lembrar(str(params.get("texto") or ""))
    if acao == "recordar":
        return _recordar()
    if acao == "wikipedia":
        return _wikipedia(str(params.get("query") or comando))
    if acao == "youtube":
        return _youtube(str(params.get("query") or ""))
    if acao == "mapa":
        return _mapa(str(params.get("lugar") or ""))
    if acao == "abrir_site":
        return _abrir_site(str(params.get("site") or ""))
    if acao == "google":
        return _google(str(params.get("query") or ""))
    return "Não entendi o pedido JARVIS."


def _cpu() -> str:
    try:
        import psutil
        uso = psutil.cpu_percent(interval=0.4)
        ram = psutil.virtual_memory().percent
        partes = [f"CPU em {uso:.0f} por cento", f"memória em {ram:.0f} por cento"]
        bat = psutil.sensors_battery()
        if bat is not None:
            partes.append(f"bateria em {bat.percent:.0f} por cento")
        return ". ".join(partes) + "."
    except Exception as exc:
        return f"Não consegui ler o hardware: {exc}"


def _lembrar(texto: str) -> str:
    texto = (texto or "").strip()
    if not texto:
        return "O que devo lembrar?"
    _MEMORIA.parent.mkdir(parents=True, exist_ok=True)
    _MEMORIA.write_text(texto, encoding="utf-8")
    return f"Anotado. Vou lembrar: {texto}"


def _recordar() -> str:
    if not _MEMORIA.exists():
        return "Não tenho nada anotado ainda. Diga: lembre que..."
    texto = _MEMORIA.read_text(encoding="utf-8").strip()
    if not texto:
        return "A memória está vazia."
    return f"Você me pediu para lembrar: {texto}"


def _wikipedia(query: str) -> str:
    q = re.sub(r"\bwikipedia\b", "", query, flags=re.I).strip(" .?")
    if not q:
        return "O que devo pesquisar na Wikipedia?"
    try:
        r = requests.get(
            "https://pt.wikipedia.org/api/rest_v1/page/summary/" + quote(q.replace(" ", "_")),
            timeout=6,
            headers={"User-Agent": "VivianeIA/1.0"},
        )
        if r.status_code == 404:
            # busca alternativa
            s = requests.get(
                "https://pt.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": q,
                    "utf8": 1,
                    "format": "json",
                    "srlimit": 1,
                },
                timeout=6,
                headers={"User-Agent": "VivianeIA/1.0"},
            )
            hits = (s.json().get("query") or {}).get("search") or []
            if not hits:
                return f"Não encontrei nada na Wikipedia sobre {q}."
            titulo = hits[0]["title"]
            r = requests.get(
                "https://pt.wikipedia.org/api/rest_v1/page/summary/" + quote(titulo.replace(" ", "_")),
                timeout=6,
                headers={"User-Agent": "VivianeIA/1.0"},
            )
        dados = r.json()
        extrato = (dados.get("extract") or "").strip()
        if not extrato:
            return f"Achei a página, mas sem resumo sobre {q}."
        # 2 frases como no original
        frases = re.split(r"(?<=[.!?])\s+", extrato)
        resumo = " ".join(frases[:2]).strip()
        return f"Segundo a Wikipedia: {resumo}"
    except Exception as exc:
        return f"Falha ao consultar a Wikipedia: {exc}"


def _youtube(query: str) -> str:
    q = (query or "").strip()
    if not q:
        return "O que procurar no YouTube?"
    url = "https://www.youtube.com/results?search_query=" + quote(q)
    webbrowser.open(url)
    return f"Abrindo YouTube com: {q}"


def _mapa(lugar: str) -> str:
    lugar = (lugar or "").strip()
    if not lugar:
        return "Qual localização?"
    url = "https://www.google.com/maps/place/" + quote(lugar)
    webbrowser.open(url)
    return f"Abrindo o mapa de {lugar}."


def _abrir_site(site: str) -> str:
    url = _SITE.get(site.lower())
    if not url:
        return f"Não conheço o site {site}."
    webbrowser.open(url)
    return f"Abrindo {site}."


def _google(query: str) -> str:
    q = (query or "").strip()
    if not q:
        return "O que pesquisar?"
    webbrowser.open("https://www.google.com/search?q=" + quote(q))
    return f"Pesquisando no Google: {q}"
