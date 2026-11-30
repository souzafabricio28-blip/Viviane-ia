"""A Casa da TV: aparelho, som e o que está na tela agora.

A grade e os favoritos continuam nos arquivos que já existem.
Pergunta sobre canal, volume ou imagem lê daqui e não abre a grade.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path

from core.settings import settings

_lock = threading.Lock()


def _arquivo() -> Path:
    pasta = Path(settings.data_dir) / "tvbox"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta / "casa.json"


def _ler() -> dict:
    caminho = _arquivo()
    if not caminho.exists():
        return {}
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return dados if isinstance(dados, dict) else {}


def _gravar(dados: dict) -> None:
    _arquivo().write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")


def _comodo(nome: str, valor: dict) -> None:
    with _lock:
        dados = _ler()
        dados[nome] = valor
        _gravar(dados)


def anotar_canal(nome: str) -> None:
    from core.skills.catalogo_tv import carregar, nome_falado

    oficial = (nome or "").strip()
    if not oficial:
        return
    canais = carregar().get("canais") or []
    numero = canais.index(oficial) + 1 if oficial in canais else 0
    _comodo("agora", {
        "tipo": "canal",
        "nome": nome_falado(oficial),
        "numero": numero,
    })


def anotar_app(nome: str) -> None:
    titulo = (nome or "").strip()
    if not titulo:
        return
    _comodo("agora", {"tipo": "app", "nome": titulo, "numero": 0})


def esquecer_agora() -> None:
    """Canal mais ou menos muda a tela sem dizer o nome. A casa não inventa."""
    _comodo("agora", {})


def anotar_som(nivel: int) -> None:
    valor = max(0, min(100, int(nivel)))
    _comodo("som", {"nivel": valor, "mudo": valor == 0})


def anotar_imagem(estado: str) -> None:
    if estado not in ("acesa", "apagada", "desligada"):
        estado = "acesa"
    with _lock:
        dados = _ler()
        aparelho = dict(dados.get("aparelho") or {})
        aparelho["imagem"] = estado
        aparelho["na_rede"] = estado != "desligada"
        dados["aparelho"] = aparelho
        _gravar(dados)


def falar_agora() -> str:
    agora = _ler().get("agora") or {}
    nome = str(agora.get("nome") or "").strip()
    if not nome:
        return ""
    if agora.get("tipo") == "canal":
        numero = int(agora.get("numero") or 0)
        if numero:
            return f"Na tela está o canal {numero}, {nome}."
        return f"Na tela está o canal {nome}."
    return f"Na tela está o {nome}."


def falar_som() -> str:
    som = _ler().get("som") or {}
    if "nivel" not in som:
        som = _som_do_arquivo()
    if "nivel" not in som:
        return ""
    nivel = int(som["nivel"])
    if nivel == 0:
        return "O volume da TV está em 0, no mudo."
    return f"O volume da TV está em {nivel}."


def falar_aparelho() -> str:
    aparelho = _ler().get("aparelho") or {}
    imagem = str(aparelho.get("imagem") or "")
    if imagem == "apagada":
        frase = "A imagem da TV está apagada. A caixa continua na rede."
    elif imagem == "desligada":
        frase = "A TV box foi desligada de vez. Por essa rede não ligo de novo."
    elif imagem == "acesa":
        frase = "A imagem da TV está acesa."
    else:
        frase = "Ainda não anotei se a imagem da TV está acesa."
    agenda = _agenda_pendente()
    if not agenda:
        return f"{frase} Não tem horário marcado."
    hora = agenda["quando"][11:16]
    if agenda["acao"] == "desligar":
        return f"{frase} Às {hora} eu desligo a caixa de vez."
    return f"{frase} Às {hora} eu apago a imagem."


def _som_do_arquivo() -> dict:
    caminho = _arquivo().with_name("volume.json")
    if not caminho.exists():
        return {}
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(dados, dict) or "nivel" not in dados:
        return {}
    nivel = int(dados["nivel"])
    return {"nivel": nivel, "mudo": nivel == 0}


def _agenda_pendente() -> dict | None:
    caminho = _arquivo().with_name("agenda.json")
    if not caminho.exists():
        return None
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    itens = dados.get("itens") if isinstance(dados, dict) else None
    agora = datetime.now()
    for item in itens or []:
        if not isinstance(item, dict):
            continue
        try:
            quando = datetime.fromisoformat(str(item.get("quando") or ""))
        except ValueError:
            continue
        if quando > agora:
            return {"acao": str(item.get("acao") or "apagar"), "quando": quando.isoformat(timespec="seconds")}
    return None
