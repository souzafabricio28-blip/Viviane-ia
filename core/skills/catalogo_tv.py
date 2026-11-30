"""Cópia local da TV box: canais do Stone TV e aplicativos instalados.

A Viviane consulta este arquivo em vez de varrer a tela o tempo todo.
"""

from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime
from pathlib import Path

from core.settings import settings
from core.skills.tvbox import _sem_acento


def arquivo_catalogo() -> Path:
    pasta = Path(settings.data_dir) / "tvbox"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta / "catalogo.json"


def carregar() -> dict:
    caminho = arquivo_catalogo()
    if not caminho.exists():
        return {"canais": [], "apps": [], "canal_atual": ""}
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"canais": [], "apps": [], "canal_atual": ""}
    dados.setdefault("canais", [])
    dados.setdefault("apps", [])
    dados.setdefault("canal_atual", "")
    return dados


def gravar(dados: dict) -> None:
    dados["atualizado"] = datetime.now().isoformat(timespec="seconds")
    arquivo_catalogo().write_text(
        json.dumps(dados, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def canais_visiveis(xml: str) -> list[dict]:
    """Cada canal visível na grade do Stone TV, com o centro para tocar."""
    lista = []
    marcas = list(re.finditer(
        r'text="([^"]*)"[^>]*resource-id="com\.gnet\.stonetv:id/txtNome"'
        r'|resource-id="com\.gnet\.stonetv:id/txtNome"[^>]*text="([^"]*)"',
        xml or "",
    ))
    for marca in marcas:
        nome = (marca.group(1) or marca.group(2) or "").strip()
        if not nome:
            continue
        trecho = (xml or "")[:marca.start()]
        pais = list(re.finditer(
            r'clickable="true"[^>]*focused="(true|false)"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"',
            trecho,
        ))
        if not pais:
            continue
        pai = pais[-1]
        x1, y1, x2, y2 = (int(pai.group(i)) for i in range(2, 6))
        lista.append({
            "nome": nome,
            "focado": pai.group(1) == "true",
            "x": (x1 + x2) // 2,
            "y": (y1 + y2) // 2,
        })
    return lista


def texto_da_lista(canais: list[str] | None = None) -> str:
    """Lista numerada para a pessoa escolher. A fala fica só na primeira linha."""
    nomes = canais if canais is not None else (carregar().get("canais") or [])
    if not nomes:
        return "Ainda não tenho a lista de canais da TV."
    linhas = [f"São {len(nomes)} canais, na lista ao lado. Diga o número ou toque no nome.", ""]
    linhas.extend(f"{i}. {nome_falado(nome)}" for i, nome in enumerate(nomes, start=1))
    return "\n".join(linhas)


_lista_ativa = False


def abrir_escolha() -> None:
    global _lista_ativa
    _lista_ativa = True


def fechar_escolha() -> None:
    global _lista_ativa
    _lista_ativa = False


def _limpar_escolha(texto: str) -> str:
    prefixos = {
        "abre", "abrir", "abra", "quero", "coloca", "poe", "bota", "vai", "ir",
        "para", "pro", "pra", "no", "na", "o", "a", "canal", "numero", "escolho", "escolhe",
    }
    partes = nome_canal(texto).split()
    while partes and partes[0] in prefixos:
        partes.pop(0)
    return " ".join(partes)


def _casar_estrito(pedido: str, canais: list[str]) -> str:
    if len(pedido) < 2:
        return ""
    achado = casar_canal(pedido, canais)
    if not achado:
        return ""
    oficial = nome_canal(achado)
    if oficial == pedido or oficial.startswith(pedido + " "):
        return achado
    if len(pedido) >= 4 and oficial.startswith(pedido):
        return achado
    return ""


def escolher_canal(texto: str) -> str | None:
    """Nome do canal escolhido na lista aberta. Vazio se o número não existe."""
    if not _lista_ativa:
        return None
    canais = carregar().get("canais") or []
    if not canais:
        return None
    vistos: list[str] = []
    for pedido in (_limpar_escolha(texto), nome_canal(texto)):
        if pedido and pedido not in vistos:
            vistos.append(pedido)
    for pedido in vistos:
        if pedido.isdigit():
            numero = int(pedido)
            if 1 <= numero <= len(canais):
                fechar_escolha()
                return canais[numero - 1]
            return ""
        achado = _casar_estrito(pedido, canais)
        if achado:
            fechar_escolha()
            return achado
    return None


def pedido_de_favoritos(texto: str) -> bool:
    """'lista de favoritos' é a lista salva, não a grade inteira."""
    bruto = nome_canal(texto)
    if "favorit" not in bruto:
        return False
    palavras = set(bruto.split())
    if palavras & {
        "tira", "tirar", "remove", "remover", "desfavorita", "desfavoritar",
        "apaga", "apagar", "favoritar", "favorita",
    }:
        return False
    if palavras & {"lista", "liste", "listar", "listem", "mostra", "mostre", "quais", "meus", "ver"}:
        return True
    return "canais" in palavras and "favoritos" in palavras


def texto_dos_favoritos() -> str:
    nomes = favoritos()
    if not nomes:
        return "Ainda não há canais favoritos."
    return f"São {len(nomes)} favoritos, na lista ao lado."


def pedido_de_lista(texto: str) -> bool:
    """Pedir a grade: 'liste os canais', 'lista os canais', 'quais canais tem'."""
    bruto = nome_canal(texto)
    if not bruto or any(p in bruto for p in ("youtube", "you tube", "inscrit", "favorit")):
        return False
    if "lista completa" in bruto or "canais completos" in bruto:
        return True
    if re.search(r"\b(?:lista|liste|listar|listem|listando)\b", bruto) and re.search(r"\bcanais\b", bruto):
        return True
    return any(p in bruto for p in (
        "lista de canais", "lista dos canais", "lista os canais", "listar os canais",
        "listar canais", "quais canais", "quais os canais", "mostra os canais",
        "mostre os canais", "me mostra os canais", "me mostre os canais",
        "todos os canais", "canais disponiveis", "que canais",
    ))


def entender_canal(texto: str) -> dict | None:
    """O que a pessoa quis dizer sobre canal, sem exigir uma frase pronta."""
    bruto = nome_canal(texto)
    if not bruto:
        return None
    if pedido_de_favoritos(texto):
        return {"acao": "listar_favoritos"}
    if pedido_de_lista(texto):
        return {"acao": "listar_canais"}
    pedido_numero = re.search(r"\bcanal\s+(\d{1,3})\b", bruto)
    if pedido_numero and "volume" not in bruto and "favorit" not in bruto:
        canais = carregar().get("canais") or []
        numero = int(pedido_numero.group(1))
        if canais and 1 <= numero <= len(canais):
            return {"acao": "canal", "valor": canais[numero - 1]}
    if len(bruto.split()) > 12:
        return None
    if any(p in bruto for p in (
        "lista", "quais canais", "qual canal", "que canal", "canal atual", "canal esta",
        "canal mais", "canal menos", "canal acima", "canal abaixo", "proximo canal",
        "canal anterior", "volume", "mudo", "mutar", " som",
    )):
        return None
    desejo = {
        "eu", "me", "quero", "queria", "quer", "vamos", "vai", "va", "ir", "para", "pro", "pra",
        "no", "na", "o", "a", "os", "as", "um", "uma", "de", "do", "da", "canal", "canais",
        "por", "favor", "tv", "box", "ai", "agora", "coloca", "poe", "bota", "muda", "abre",
        "abrir", "abra", "passa", "passar", "deixa", "botar", "assistir", "veja", "olha",
    }
    partes = bruto.split()
    tem_canal = "canal" in partes
    resto = [p for p in partes if p not in desejo]
    pedido = " ".join(resto)
    canais = carregar().get("canais") or []
    if not canais:
        return None
    if pedido.isdigit() and (tem_canal or len(partes) <= 4):
        numero = int(pedido)
        if 1 <= numero <= len(canais):
            return {"acao": "canal", "valor": canais[numero - 1]}
        return {"acao": "canal", "valor": pedido}
    if not pedido and tem_canal:
        return {"acao": "listar_canais"}
    if not pedido:
        return None
    achado = _casar_estrito(pedido, canais)
    if achado:
        return {"acao": "canal", "valor": achado}
    return None


def arquivo_favoritos() -> Path:
    return arquivo_catalogo().with_name("favoritos.json")


def favoritos() -> list[str]:
    caminho = arquivo_favoritos()
    if not caminho.exists():
        return []
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if isinstance(dados, dict):
        dados = dados.get("canais") or []
    canais = carregar().get("canais") or []
    oficial = {nome_canal(nome): nome for nome in canais}
    saida = []
    for item in dados:
        nome = oficial.get(nome_canal(str(item)))
        if nome and nome not in saida:
            saida.append(nome)
    return saida


def _gravar_favoritos(nomes: list[str]) -> None:
    arquivo_favoritos().write_text(
        json.dumps(nomes, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def canal_citado(texto: str) -> str:
    """O canal citado na frase, pelo número da lista ou pelo nome."""
    canais = carregar().get("canais") or []
    if not canais:
        return ""
    bruto = nome_canal(texto)
    numeros = re.findall(r"\b(\d{1,3})\b", bruto)
    if numeros:
        numero = int(numeros[-1])
        if 1 <= numero <= len(canais):
            return canais[numero - 1]
    partes = [
        p for p in bruto.split()
        if not p.startswith("favorit") and p not in {
            "tira", "tirar", "remove", "remover", "desfavorita", "desfavoritar",
            "adiciona", "adicionar", "coloca", "aos", "nos", "dos", "favoritos", "favorito",
        }
    ]
    return _casar_estrito(_limpar_escolha(" ".join(partes)), canais)


def entender_favorito(texto: str) -> dict | None:
    """Favoritar ou tirar um canal da lista ao lado do globo."""
    bruto = nome_canal(texto)
    if pedido_de_favoritos(texto):
        return {"acao": "listar_favoritos", "valor": ""}
    if "favorit" not in bruto:
        return None
    if set(bruto.split()) <= {"favorito", "favoritos", "botao", "tecla", "o", "a"}:
        return None
    tirar = any(p in bruto.split() for p in (
        "tira", "tirar", "remove", "remover", "desfavorita", "desfavoritar", "apaga", "apagar",
    )) or "dos favoritos" in bruto
    nome = canal_citado(texto)
    acao = "desfavoritar_canal" if tirar else "favoritar_canal"
    return {"acao": acao, "valor": nome}


def adicionar_favorito(nome: str) -> str:
    if not nome:
        return "Diga o canal para favoritar. Por exemplo: favoritar canal 28."
    atual = favoritos()
    falado = nome_falado(nome)
    if nome in atual:
        return f"{falado} já está nos favoritos."
    atual.append(nome)
    _gravar_favoritos(atual)
    return f"Favoritei {falado}. Ele ficou na lista ao lado."


def remover_favorito(nome: str) -> str:
    if not nome:
        return "Diga qual favorito quer tirar."
    atual = favoritos()
    falado = nome_falado(nome)
    if nome not in atual:
        return f"{falado} não está nos favoritos."
    atual.remove(nome)
    _gravar_favoritos(atual)
    return f"Tirei {falado} dos favoritos."


def nome_falado(texto: str) -> str:
    return (texto or "").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").strip()


def nome_canal(texto: str) -> str:
    """Iguala o que foi falado com o nome da cópia, sem acento nem símbolo."""
    texto = (texto or "").replace("&amp;", " ").replace("&lt;", " ").replace("&gt;", " ")
    texto = _sem_acento(texto)
    texto = re.sub(r"[^a-z0-9]+", " ", texto).strip()

    def juntar(achado: re.Match[str]) -> str:
        if achado.group(1) in {"canal", "canais", "numero"}:
            return achado.group(0)
        return achado.group(1) + achado.group(2)

    return re.sub(r"([a-z]+) (\d+)\b", juntar, texto)


def casar_canal(pedido: str, nomes: list[str]) -> str:
    """O nome oficial do que a pessoa falou. Empate fica no canal mais curto."""
    alvo = nome_canal(pedido)
    if not alvo:
        return ""
    palavras = alvo.split()
    melhor = ""
    nota = 0
    sobra = 999
    for nome in nomes:
        texto = nome_canal(nome)
        tokens = texto.split()
        if texto == alvo:
            pontos, extra = 4, 0
        elif tokens[:len(palavras)] == palavras:
            pontos, extra = 3, len(tokens) - len(palavras)
        elif all(palavra in tokens for palavra in palavras):
            pontos, extra = 2, max(0, len(tokens) - len(palavras))
        elif alvo in texto:
            pontos, extra = 1, abs(len(texto) - len(alvo))
        else:
            continue
        if pontos > nota or (pontos == nota and extra < sobra):
            nota = pontos
            sobra = extra
            melhor = nome
    return melhor


def casar_app(pedido: str, apps: list[dict]) -> dict | None:
    alvo = _sem_acento(pedido).strip()
    if not alvo:
        return None
    melhor = None
    nota = 0
    for app in apps:
        texto = _sem_acento(str(app.get("nome", "")))
        pacote = _sem_acento(str(app.get("pacote", "")))
        if texto == alvo or pacote == alvo:
            pontos = 3
        elif texto.startswith(alvo) or alvo in texto:
            pontos = 2
        else:
            pontos = 0
        if pontos > nota:
            nota = pontos
            melhor = app
    return melhor


def indice(nome: str, nomes: list[str]) -> int:
    chave = nome_canal(nome)
    for i, item in enumerate(nomes):
        if nome_canal(item) == chave:
            return i
    return -1


def pulos_ate(
    visiveis: list[str], oficial: str, ordem: list[str], fino: bool = False,
) -> tuple[str, int, bool] | None:
    """Direção, quantas páginas e se o rolamento é curto.

    Longe, anda páginas inteiras parando antes. Perto, anda pouco para não pular nome.
    """
    alvo = indice(oficial, ordem)
    posicoes = [indice(nome, ordem) for nome in visiveis]
    posicoes = [i for i in posicoes if i >= 0]
    if alvo < 0 or not posicoes:
        return ("desce", 1, True)
    if min(posicoes) <= alvo <= max(posicoes):
        return None
    if alvo < min(posicoes):
        distancia = min(posicoes) - alvo
        direcao = "sobe"
    else:
        distancia = alvo - max(posicoes)
        direcao = "desce"
    if fino or distancia <= 8:
        return (direcao, 1, True)
    return (direcao, max(1, min(distancia // 12, 8)), False)


def cruzou_o_alvo(
    antes: list[str], depois: list[str], oficial: str, ordem: list[str],
) -> bool:
    """A rolagem passou do canal e ele ficou entre as duas páginas."""
    alvo = indice(oficial, ordem)
    origem = [indice(nome, ordem) for nome in antes]
    destino = [indice(nome, ordem) for nome in depois]
    origem = [i for i in origem if i >= 0]
    destino = [i for i in destino if i >= 0]
    if alvo < 0 or not origem or not destino:
        return False
    return (max(origem) < alvo < min(destino)) or (max(destino) < alvo < min(origem))


def _rotulo_apk(caminho: Path) -> str:
    aapt = Path.home() / "AppData/Local/Android/Sdk/build-tools/35.0.0/aapt.exe"
    if not aapt.exists() or not caminho.exists():
        return ""
    try:
        proc = subprocess.run(
            [str(aapt), "dump", "badging", str(caminho)],
            capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace",
            creationflags=0x08000000,
        )
    except (subprocess.TimeoutExpired, OSError):
        return ""
    achado = re.search(r"application-label:'([^']+)'", proc.stdout or "")
    return achado.group(1).strip() if achado else ""


def copiar_da_caixa(caixa) -> dict:
    """Lê a grade de canais e os aplicativos e grava a cópia neste PC."""
    canais, atual = _colher_canais(caixa)
    apps = _colher_apps(caixa)
    dados = {"canais": canais, "apps": apps, "canal_atual": atual}
    gravar(dados)
    return dados


def _colher_canais(caixa) -> tuple[list[str], str]:
    caixa._abrir_grade()
    for _ in range(25):
        antes = [item["nome"] for item in canais_visiveis(caixa._ui())]
        caixa._rolar_grade("sobe")
        time_sleep()
        depois = [item["nome"] for item in canais_visiveis(caixa._ui())]
        if depois == antes:
            break
    ordem: list[str] = []
    atual = ""
    parado = 0
    for _ in range(80):
        visiveis = canais_visiveis(caixa._ui())
        if not atual:
            atual = next((item["nome"] for item in visiveis if item["focado"]), "")
        novos = [item["nome"] for item in visiveis if item["nome"] not in ordem]
        if novos:
            ordem.extend(novos)
            parado = 0
        else:
            parado += 1
            if parado >= 2:
                break
        caixa._rolar_grade("desce")
        time_sleep()
    return ordem, atual


def time_sleep() -> None:
    import time
    time.sleep(0.35)


_NOMES_APP = {
    "com.gnet.stonetv": "Stone TV",
    "com.brave.browser": "Brave",
    "com.android.chrome": "Chrome",
    "com.google.android.youtube.tv": "YouTube",
    "com.netflix.mediaclient": "Netflix",
    "org.xbmc.kodi": "Kodi",
    "net.emotn.screencast": "Espelhamento",
    "com.android.vending": "Play Store",
    "com.android.puretv": "Pure TV",
    "com.softwinner.fireplayer": "Fire Player",
    "com.softwinner.TvdVideo": "Vídeo",
    "com.softwinner.TvdFileManager": "Arquivos",
    "com.gecen.store": "Loja",
    "com.gecen.atvremote": "Controle remoto",
}


def _colher_apps(caixa) -> list[dict]:
    saida = caixa.shell("pm list packages -3")
    apps = []
    for linha in saida.splitlines():
        if not linha.startswith("package:"):
            continue
        pacote = linha.split(":", 1)[1].strip()
        nome = _NOMES_APP.get(pacote) or pacote.rsplit(".", 1)[-1]
        apps.append({"nome": nome, "pacote": pacote})
    apps.sort(key=lambda item: _sem_acento(item["nome"]))
    return apps
    aapt = Path.home() / "AppData/Local/Android/Sdk/build-tools/35.0.0/aapt.exe"
    if not aapt.exists() or not caminho.exists():
        return ""
    try:
        proc = subprocess.run(
            [str(aapt), "dump", "badging", str(caminho)],
            capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace",
            creationflags=0x08000000,
        )
    except (subprocess.TimeoutExpired, OSError):
        return ""
    achado = re.search(r"application-label:'([^']+)'", proc.stdout or "")
    return achado.group(1).strip() if achado else ""
