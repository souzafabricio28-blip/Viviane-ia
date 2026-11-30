"""Controle da TV box RPC Plus pela rede, pelo mesmo ADB usado na casa.

A caixa fica em 192.168.2.114 no cabo (DHCP). O Wi-Fi antigo (.103) e o IP
fixo antigo (.100) podem sumir. Apagar a tela só corta a imagem HDMI e deixa
a rede de pé. Desligar de vez corta a energia e o Wake-on-LAN não acorda
essa placa: aí só o controle físico liga.
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from core.settings import settings

log = logging.getLogger("Viviane.TvBox")

_SEM_JANELA = 0x08000000

_YOUTUBE = "com.google.android.youtube.tv/com.google.android.apps.youtube.tv.activity.ShellActivity"
_BRAVE = "com.brave.browser/com.google.android.apps.chrome.Main"
_YOUTUBE_URL = "https://m.youtube.com/"
_AVMUTE = "/sys/class/hdmi/hdmi/attr/avmute"

# Frases já normalizadas (sem acento). A ordem importa: o mais específico primeiro.
# Cobre o controle da RPC Plus (o completo, com números, e o curto que a loja envia)
# e as teclas extras que o mapa da própria caixa reconhece.
_ACOES = (
    (("modo escuro", "deixe escuro", "deixa escuro", "tema escuro", "tela escura"), "escuro"),
    (("modo claro", "deixe claro", "deixa claro", "tema claro", "tela clara"), "claro"),
    (("fixar", "fixa", "somente a aba", "so a aba", "só a aba"), "fixar_youtube"),
    (("memoria", "memória", "quanto de ram", "quanta memoria"), "memoria"),
    (("armazenamento", "espaco", "espaço", "quanto de disco"), "armazenamento"),
    (("reiniciar", "reinicie", "reboot"), "reiniciar"),
    (("apagar a tela", "apagar a imagem", "apaga a tela", "apaga a imagem", "desligar a tela", "desliga a tela"), "apagar"),
    (("acender", "ligar a tela", "liga a tela", "ligar a tv", "liga a tv", "acordar a tv", "acorda a tv"), "acender"),
    (("desligar a tv", "desliga a tv", "desligar a tv box", "desliga a tv box",
      "desligar a caixa", "desliga a caixa", "desligar o aparelho", "desliga o aparelho",
      "desligar tvbox", "desliga tvbox", "desligar tv box", "desliga tv box"), "desligar"),
    (("voltar rapido", "retroceder", "rebobinar"), "retroceder"),
    (("avancar rapido", "adiantar"), "adiantar"),
    (("zoom mais", "aumentar o zoom", "aproxima"), "zoom_mais"),
    (("zoom menos", "diminuir o zoom", "afasta"), "zoom_menos"),
    (("zoom",), "zoom"),
    (("canal mais", "proximo canal", "canal acima", "sobe o canal"), "canal_mais"),
    (("canal menos", "canal anterior", "canal abaixo", "desce o canal"), "canal_menos"),
    (("pagina acima", "pagina mais", "sobe a pagina", "scroll para cima", "rolar para cima", "rola para cima"), "pagina_acima"),
    (("pagina abaixo", "pagina menos", "desce a pagina", "scroll para baixo", "rolar para baixo", "rola para baixo", "scroll abaixo", "descer a pagina", "scroll", "pagina inteira"), "pagina_abaixo"),
    (("volume mais", "aumentar o volume", "aumenta o volume", "sobe o volume"), "volume_mais"),
    (("volume menos", "diminuir o volume", "diminui o volume", "abaixa o volume", "baixar o volume", "baixar volume", "baixa o volume"), "volume_menos"),
    (("play", "pausar", "pausa", "pause", "continuar", "pare o video", "para o video", "pare o youtube", "para o youtube", "parar o youtube"), "play"),
    (("parar o video", "parar o filme", "stop"), "stop"),
    (("proximo", "proxima", "avancar"), "proximo"),
    (("anterior", "faixa anterior", "musica anterior"), "anterior"),
    (("mudo", "mutar", "muda", "mute", "mutem", "silenciar", "sem som", "deixa muda", "deixe muda", "fica muda"), "mudo"),
    (("menu",), "menu"),
    (("mouse", "cursor"), "mouse"),
    (("configuracoes", "configuracao", "ajustes"), "ajustes"),
    (("aplicativos", "lista de apps", "abrir os apps", "apps"), "apps"),
    (("pesquisar", "procurar", "buscar", "busca"), "busca"),
    (("legenda", "legendas"), "legenda"),
    (("faixa de audio", "trocar o audio", "trocar audio", "audio"), "audio"),
    (("guia", "epg", "programacao"), "guia"),
    (("informacao", "info"), "info"),
    (("botao vermelho", "tecla vermelha", "vermelho"), "vermelho"),
    (("botao verde", "tecla verde", "verde"), "verde"),
    (("botao amarelo", "tecla amarela", "amarelo"), "amarelo"),
    (("botao azul", "tecla azul", "azul"), "azul"),
    (("favorito", "favoritos"), "favorito"),
    (("ajuda",), "ajuda"),
    (("expandir", "tela cheia"), "expandir"),
    (("proporcao", "aspecto", "formato da tela"), "formato"),
    (("filmes", "filme"), "filmes"),
    (("netflix",), "netflix"),
    (("kodi",), "kodi"),
    (("stonetv", "stone tv", "stone"), "stonetv"),
    (("chrome",), "chrome"),
    (("espelhamento", "screencast", "espelhar"), "espelhar"),
    (("navegador do sistema", "browser"), "browser"),
    (("brave", "navegador"), "brave"),
    (("youtube", "you tube"), "youtube"),
    (("print", "screenshot", "captura"), "print_tela"),
    (("apagar letra", "apagar o texto", "apagar o numero", "backspace", "delete"), "apagar_letra"),
    (("para cima", "seta para cima", "seta cima", "subir", "cima"), "cima"),
    (("para baixo", "seta para baixo", "seta baixo", "descer", "baixo"), "baixo"),
    (("para a esquerda", "esquerda"), "esquerda"),
    (("para a direita", "direita"), "direita"),
    (("confirmar", "selecionar", "enter", "ok"), "ok"),
    (("tela inicial", "ir para home", "botao home", "casinha", "inicio", "home"), "home"),
    (("voltar",), "voltar"),
    (("botao power", "tecla power", "botao de energia", "power"), "power"),
    (("status", "esta ligada", "ta ligada", "tá ligada", "tv esta ligada", "tv ta ligada"), "status"),
)

# Tecla que o `input keyevent` desta caixa entende. As com nome são as do mapa dela.
_TECLAS = {
    "cima": "19",
    "baixo": "20",
    "esquerda": "21",
    "direita": "22",
    "ok": "23",
    "home": "3",
    "voltar": "4",
    "menu": "82",
    "mouse": "KEYCODE_MOUSE",
    "volume_mais": "24",
    "volume_menos": "25",
    "mudo": "164",
    "play": "85",
    "stop": "86",
    "proximo": "87",
    "anterior": "88",
    "retroceder": "89",
    "adiantar": "90",
    "canal_mais": "166",
    "canal_menos": "167",
    "pagina_acima": "92",
    "pagina_abaixo": "93",
    "ajustes": "176",
    "apps": "KEYCODE_APPS",
    "busca": "84",
    "info": "165",
    "legenda": "KEYCODE_SUBTITLE",
    "audio": "KEYCODE_AUDIO",
    "guia": "172",
    "vermelho": "183",
    "verde": "184",
    "amarelo": "185",
    "azul": "186",
    "zoom_mais": "168",
    "zoom_menos": "169",
    "zoom": "KEYCODE_ZOOM",
    "favorito": "KEYCODE_FAVOURITE",
    "ajuda": "KEYCODE_HELP",
    "filmes": "KEYCODE_MOVIE",
    "expandir": "KEYCODE_EXPAND",
    "formato": "KEYCODE_TV_SYSTEM",
    "browser": "KEYCODE_BROWSER",
    "apagar_letra": "67",
}

_FALA = {
    "cima": "para cima",
    "baixo": "para baixo",
    "esquerda": "para a esquerda",
    "direita": "para a direita",
    "ok": "ok",
    "home": "a tela inicial",
    "voltar": "voltar",
    "menu": "menu",
    "mouse": "mouse",
    "volume_mais": "volume mais",
    "volume_menos": "volume menos",
    "mudo": "mudo",
    "play": "play e pausa",
    "stop": "parar",
    "proximo": "próximo",
    "anterior": "anterior",
    "retroceder": "voltar rápido",
    "adiantar": "adiantar",
    "canal_mais": "canal mais",
    "canal_menos": "canal menos",
    "pagina_acima": "página acima",
    "pagina_abaixo": "página abaixo",
    "ajustes": "configurações",
    "apps": "aplicativos",
    "busca": "busca",
    "info": "info",
    "legenda": "legenda",
    "audio": "áudio",
    "guia": "guia",
    "vermelho": "vermelho",
    "verde": "verde",
    "amarelo": "amarelo",
    "azul": "azul",
    "zoom_mais": "zoom mais",
    "zoom_menos": "zoom menos",
    "zoom": "zoom",
    "favorito": "favorito",
    "ajuda": "ajuda",
    "filmes": "filmes",
    "expandir": "tela cheia",
    "formato": "formato da tela",
    "browser": "navegador do sistema",
    "apagar_letra": "apagar",
}

_PACOTES = {
    "netflix": ("com.netflix.mediaclient", "Netflix"),
    "kodi": ("org.xbmc.kodi", "Kodi"),
    "stonetv": ("com.gnet.stonetv", "Stone TV"),
    "chrome": ("com.android.chrome", "Chrome"),
    "espelhar": ("net.emotn.screencast", "espelhamento"),
}


def fala_da_tv(texto: str) -> bool:
    c = texto.lower()
    return any(marca in c for marca in (
        "tv box", "tvbox", " na tv", " da tv", " a tv", "na caixa", "rpc plus", "rpcplus",
        "apptv", "app tv", "do aparelho", "no aparelho",
    ))


def _minutos_pedidos(texto: str) -> int | None:
    """'30 mn', '30 min', 'meia hora' ou '2 horas'."""
    if re.search(r"\bmeia hora\b", texto):
        return 30
    horas = re.search(r"\b(\d+)\s*(?:horas?|h)\b", texto)
    if horas:
        return max(1, min(24 * 60, int(horas.group(1)) * 60))
    minutos = re.search(r"\b(\d+)\s*(?:minutos?|mins?|mn)\b", texto)
    if minutos:
        return max(1, min(24 * 60, int(minutos.group(1))))
    return None


def _pedido_agenda(texto: str) -> dict | None:
    """'agende para desligar a tv em 30 mn' marca a hora. Não é pausa."""
    c = _ajeita_comando(texto)
    if _tela_do_pc(c) or not re.search(r"\b(?:tv|tvbox|caixa)\b", c):
        return None
    if re.search(r"\b(?:cancel\w*|desmarca\w*)\b", c) and re.search(r"\b(?:deslig|apag|agenda)\b", c):
        return {"intent": "tvbox", "parametros": {"acao": "cancelar_agenda"}}
    if not re.search(r"\b(?:deslig\w*|apag\w*)\b", c):
        return None
    if not (
        re.search(r"\b(?:agend\w*|program\w*|marque|marca|daqui|dentro)\b", c)
        or re.search(r"\bem\b", c)
    ):
        return None
    minutos = _minutos_pedidos(c)
    if not minutos:
        return None
    modo = "desligar" if re.search(r"\btv\s*box\b|\btvbox\b", c) else "apagar"
    return {"intent": "tvbox", "parametros": {"acao": "agendar", "valor": str(minutos), "onde": modo}}


def _e_previsao(texto: str) -> bool:
    """Pergunta de clima. 'para Jandira' aqui é a cidade, não o botão de pausa."""
    c = _sem_acento(texto)
    return re.search(r"\b(?:previs\w*|clima|temperatura|vai chover|como esta o tempo)\b", c) is not None


def _para_e_verbo(texto: str) -> bool:
    """'para' só é pausa no começo da frase. No meio, é preposição: 'tempo para Jandira'."""
    palavras = re.findall(r"[a-z0-9]+", texto)
    if "para" not in palavras:
        return False
    i = palavras.index("para")
    if i > 1:
        return False
    if re.search(r"(?<![a-z])para(?![a-z])\s+(?:a\s+|o\s+)?(?:esquerda|direita|cima|baixo)", texto):
        return False
    resto = palavras[i + 1:]
    if any(p in texto for p in ("youtube", "you tube", "video", "filme", "desenho")):
        return True
    if not resto:
        return True
    if re.match(r"(?:deslig|apag|liga|abr|coloc|aument|diminu|baixar|subir|quando|onde|que|quem|qual|como)", resto[0]):
        return False
    if resto[0] in {"a", "o", "os", "as"} and len(resto) > 1 and resto[1] not in {"tv", "caixa", "tela"}:
        return False
    return True


def _pedido_pausa(texto: str) -> bool:
    """Parar ou pausar um vídeo. 'para a esquerda' e 'agende para desligar' não são pausa."""
    if _e_previsao(texto):
        return False
    if re.search(r"(?<![a-z])para(?![a-z])\s+(?:a\s+|o\s+)?(?:esquerda|direita|cima|baixo)", texto):
        return False
    if re.search(r"\bpara\s+(?:deslig|apag|lig|abr|coloc|aument|diminu|baixar|subir)\w*", texto):
        texto = re.sub(r"\bpara\b", " ", texto)
    tem_pausa = re.search(r"(?<![a-z])(?:pare|parar|pausa|pausar|pause|stop)(?![a-z])", texto)
    if not tem_pausa and not _para_e_verbo(texto):
        return False
    if any(p in texto for p in ("youtube", "you tube", "video", "filme", "desenho")):
        return True
    return fala_da_tv(texto)


def _contem(texto: str, frase: str) -> bool:
    """'desligar' não casa dentro de 'desligado'. 'ligar' não dispara em 'desligar'."""
    if frase.startswith("liga"):
        return re.search(rf"(?<!des)(?<![a-z0-9]){re.escape(frase)}(?![a-z0-9])", texto) is not None
    if " " not in frase:
        # Sempre borda de palavra: "desliga" ≠ "desligado", "mute" ≠ "muted".
        return re.search(rf"(?<![a-z0-9]){re.escape(frase)}(?![a-z0-9])", texto) is not None
    return frase in texto


def _vezes(texto: str) -> int:
    achado = re.search(r"(\d+)\s+vez", texto)
    if achado:
        return max(1, min(20, int(achado.group(1))))
    nomes = {"uma": 1, "duas": 2, "dois": 2, "tres": 3, "quatro": 4, "cinco": 5}
    escrito = re.search(r"(uma|duas|dois|tres|quatro|cinco)\s+vez", texto)
    if escrito:
        return nomes[escrito.group(1)]
    achado = re.search(r"(?:subir|descer|cima|baixo|esquerda|direita)\s+(\d+)", texto)
    if not achado:
        return 1
    return max(1, min(20, int(achado.group(1))))


def _sem_acento(texto: str) -> str:
    tabela = str.maketrans("áàâãäéèêëíìîïóòôõöúùûüç", "aaaaaeeeeiiiiooooouuuuc")
    return texto.lower().translate(tabela)


_VER_TELA = (
    "o que esta na tela", "o que tem na tela", "o que aparece", "olha a tela", "olhe a tela",
    "veja a tela", "ve a tela", "o que esta passando", "o que ta passando", "identifica a tela",
    "le a tela", "ler a tela", "o que voce ve", "o que vc ve",
    "o que esta sendo executado", "o que ta sendo executado", "quais arquivos", "que arquivos",
)
_TELA_DO_PC = ("computador", "neste pc", "no pc", "do pc", "deste pc")
_NAO_E_VIDEO = {
    "youtube", "you tube", "brave", "netflix", "kodi", "chrome", "stone", "stonetv",
    "menu", "volume", "tela", "tv", "caixa", "navegador", "home", "mouse",
}


def _limpa_titulo(bruto: str) -> str:
    titulo = re.sub(r"\s+", " ", bruto).strip(" .,!?:;")
    titulo = re.sub(r"\s+na (tv box|tv|caixa).*$", "", titulo).strip()
    titulo = re.sub(r"^(arquivo|pasta|video|filme)\s+", "", titulo).strip()
    if len(titulo) < 3 or titulo in _NAO_E_VIDEO:
        return ""
    return titulo


def _onde_pedido(texto: str) -> str:
    """brave ou aplicativo, se a frase escolheu um dos dois YouTube."""
    if any(p in texto for p in ("no brave", "na brave", "pelo brave", "no navegador")):
        return "brave"
    if any(p in texto for p in (
        "youtube do aparelho", "do aparelho", "no aplicativo", "aplicativo do youtube",
    )):
        return "aplicativo"
    return ""


def qual_youtube(pacote: str, linhas: list[dict]) -> str:
    """O que está na frente: aplicativo, brave (página do YouTube) ou outro."""
    pacote = pacote or ""
    if "youtube" in pacote and "brave" not in pacote:
        return "aplicativo"
    texto = " ".join(_sem_acento(str(item.get("t", ""))) for item in linhas)
    if "brave" in pacote or "chrome" in pacote:
        return "brave" if "youtube" in texto else "navegador"
    return "outro"


_NOME_YOUTUBE = {
    "brave": "YouTube do Brave",
    "aplicativo": "YouTube do aparelho",
    "navegador": "Brave",
    "outro": "tela",
}


def _pedido_video(texto: str) -> tuple[str, bool] | None:
    """Título para tocar, e se pediu tela cheia. None se a frase não for isso."""
    cheia = "em tela cheia" in texto
    verbo = (
        r"(?<![a-z])(?:executar|executa|execute|tocar|toca|toque|passar|passa|passe|"
        r"assistir|assiste|colocar|coloca|ponha|poe|botar|bota)(?![a-z])"
        r"\s+(?:o |a |um |uma )?"
    )
    calda = (
        r"(?:\s+no brave|\s+na brave|\s+pelo brave|\s+no navegador|"
        r"\s+no youtube do aparelho|\s+do aparelho|\s+no aplicativo|"
        r"\s+na (?:tv box|tv|caixa))*\s*$"
    )
    if cheia:
        pedido = re.search(verbo + r"(.+?)\s+em tela cheia" + calda, texto)
    else:
        pedido = re.search(verbo + r"(.+?)" + calda, texto)
    if not pedido:
        return None
    if not cheia and not fala_da_tv(texto) and not _onde_pedido(texto):
        if not any(p in texto for p in ("youtube", "video", "filme", "episodio")):
            return None
    titulo = _limpa_titulo(pedido.group(1))
    if not titulo:
        return None
    return titulo, cheia


def _pede_para_ver(texto: str) -> bool:
    return any(frase in texto for frase in _VER_TELA)


def _pedido_scroll(texto: str) -> dict | None:
    """Rolar a página da TV. 'No computador' continua sendo deste PC."""
    if _tela_do_pc(texto):
        return None
    if not any(p in texto for p in ("scroll", "rolar", "rola ", "rola o", "pagina")):
        return None
    if not any(p in texto for p in ("baixo", "abaixo", "desce", "abaixa", "cima", "acima", "sobe", "inteira", "scroll", "rolar")):
        return None
    subir = any(p in texto for p in ("cima", "acima", "sobe", "para cima")) and not any(
        p in texto for p in ("baixo", "abaixo", "desce", "para baixo")
    )
    params: dict = {"acao": "pagina_acima" if subir else "pagina_abaixo"}
    vezes = _vezes(texto)
    if vezes > 1:
        params["vezes"] = vezes
    return {"intent": "tvbox", "parametros": params}


def _pedido_midia(texto: str) -> dict | None:
    """YouTube, play e busca vão para a TV, salvo se a frase citar o computador."""
    if _tela_do_pc(texto):
        return None
    if re.search(r"(?:inicio|home|comeco).{0,24}youtube|youtube.{0,16}(?:inicio|home)", texto):
        acao = "youtube_brave" if "brave" in texto or "navegador" in texto else "inicio_youtube"
        return {"intent": "tvbox", "parametros": {"acao": acao}}
    if re.search(r"(?<![a-z])(?:abrir|abre|abra)(?![a-z]).{0,16}youtube", texto):
        acao = "youtube_brave" if "brave" in texto or "navegador" in texto else "youtube"
        return {"intent": "tvbox", "parametros": {"acao": acao}}
    busca = re.search(
        r"(?:busque|busca|buscar|pesquis\w*|procur\w*)\s+(?:no |na |em |o )?youtube\s+(.+)",
        texto,
    )
    if busca:
        titulo = _limpa_titulo(busca.group(1))
        if titulo:
            return {"intent": "tvbox", "parametros": {"acao": "tocar", "valor": titulo}}
    if re.search(r"(?<![a-z])(?:deu play|da play|dar play|de play|desplay|play)(?![a-z])", texto):
        achado = re.search(r"(?:video|filme|episodio)\s+(.+)", texto)
        titulo = _limpa_titulo(achado.group(1)) if achado else ""
        if not titulo:
            nomeado = re.search(r"(?:play|desplay)\s+(?:no|na|em)\s+(.+)", texto)
            titulo = _limpa_titulo(nomeado.group(1)) if nomeado else ""
        if titulo in ("que esta na tela", "que ta na tela", "da tela", "na tela", "video", "filme", "episodio"):
            titulo = ""
        if titulo:
            return {"intent": "tvbox", "parametros": {"acao": "tocar", "valor": titulo, "tela_cheia": True}}
        if any(p in texto for p in ("video", "filme", "episodio")):
            return {"intent": "tvbox", "parametros": {"acao": "play_visivel"}}
        return {"intent": "tvbox", "parametros": {"acao": "play"}}
    return None


def _tela_do_pc(texto: str) -> bool:
    return any(marca in texto for marca in _TELA_DO_PC)


# Controles do que está passando na TV. Não precisam da palavra "tv".
# O que cita o computador, uma janela ou uma música fica no PC.
_CONTROLES_DA_TELA = (
    (("sair da tela cheia", "sai da tela cheia", "minimizar a tela", "minimiza a tela",
      "minimizar o video", "minimiza o video", "reduz a tela", "reduzir a tela",
      "tira a tela cheia", "tirar a tela cheia", "minimizar", "minimiza"), "minimizar"),
    (("voltar rapido", "retroceder", "rebobinar", "volta o video", "volta um pouco"), "retroceder"),
    (("avancar rapido", "adiantar", "adianta o video", "pula para frente"), "adiantar"),
    (("volume no maximo", "volume maximo", "som no maximo", "som no talo"), "volume_max"),
    (("volume no minimo", "volume minimo", "som no minimo"), "volume_min"),
    (("volume mais", "aumentar o volume", "aumenta o volume", "aumenta volume", "aumentar volume",
      "sobe o volume", "subir o volume", "subir volume", "aumentar o som", "aumenta o som",
      "sobe o som", "som mais alto", "mais alto", "deixa mais alto"), "volume_mais"),
    (("volume menos", "diminuir o volume", "diminui o volume", "diminuir volume", "diminui volume",
      "abaixa o volume", "abaixar o volume", "abaixar volume", "diminuir o som", "diminui o som",
      "abaixa o som", "som mais baixo", "mais baixo", "deixa mais baixo", "abaixa",
      "baixar o volume", "baixar volume", "baixa o volume", "baixa volume"), "volume_menos"),
    (("ativar o som", "desmutar", "tirar do mudo", "ativa o som", "liga o som"), "ativar_som"),
    (("mudo", "mutar", "muda", "mute", "mutem", "silenciar", "sem som", "tira o som", "muta",
      "mute o volume", "muta o volume", "coloca no mudo", "volume zero",
      "deixa muda", "deixe muda", "fica muda", "fique muda"), "mudo"),
    (("canal mais", "proximo canal", "canal acima", "sobe o canal"), "canal_mais"),
    (("canal menos", "canal anterior", "canal abaixo", "desce o canal"), "canal_menos"),
    (("proximo video", "proxima video", "proximo", "proxima"), "proximo"),
    (("video anterior", "anterior"), "anterior"),
    (("avancar", "avanca", "passa pra frente", "ir para frente"), "avancar"),
    (("colocar em tela cheia", "tela cheia", "expandir", "modo tela cheia"), "expandir"),
    (("recarregar", "atualizar a pagina", "atualiza a pagina", "recarrega a pagina"), "recarregar"),
    (("legenda", "legendas"), "legenda"),
    (("pausa", "pausar", "pause"), "play"),
    (("para cima", "seta para cima", "seta cima", "subir", "cima"), "cima"),
    (("para baixo", "seta para baixo", "seta baixo", "descer", "baixo"), "baixo"),
    (("para a esquerda", "esquerda"), "esquerda"),
    (("para a direita", "direita"), "direita"),
    (("confirmar", "enter", "ok"), "ok"),
    (("tela inicial", "botao home", "casinha", "home"), "home"),
    (("menu",), "menu"),
    (("voltar", "volta", "volta atras"), "voltar"),
)


def _fala_do_pc(texto: str) -> bool:
    if _tela_do_pc(texto):
        return True
    if "minim" in texto and "tudo" in texto:
        return True
    return any(p in texto for p in (
        "janela", "windows", "area de trabalho", "musica", "faixa", "spotify",
    ))


def _controle_da_tela(texto: str) -> str | None:
    """Volume, voltar, avançar e o resto do controle, em cima do que está na TV."""
    if _fala_do_pc(texto) or "zoom" in texto:
        return None
    for frases, nome in _CONTROLES_DA_TELA:
        if any(_contem(texto, frase) for frase in frases):
            return nome
    return None


def _degrau(percent: int) -> int:
    """0, 5, 10, 15 … 100."""
    percent = max(0, min(100, int(percent)))
    return int((percent + 2) // 5 * 5)


def indice_do_percent(percent: int, topo: int = 15) -> int:
    """A caixa mede o som de 0 a 15. O número pedido entra direto, sem %."""
    if topo <= 0:
        return 0
    numero = max(0, min(100, int(percent)))
    return min(topo, int(numero * topo / 100 + 0.5))


def percent_do_indice(indice: int, topo: int = 15) -> int:
    if topo <= 0:
        return 0
    return _degrau(indice * 100 / topo)


def indice_do_passo(
    nivel: int,
    topo: int = 15,
    anterior: int | None = None,
    indice_anterior: int | None = None,
) -> int:
    """Sobe ou desce o som de verdade quando o passo de 5 cairia no mesmo índice."""
    nivel = _degrau(nivel)
    indice = indice_do_percent(nivel, topo)
    if anterior is None or indice_anterior is None or topo <= 0:
        return indice
    anterior = _degrau(anterior)
    indice_anterior = max(0, min(topo, int(indice_anterior)))
    if nivel == anterior:
        return indice_anterior
    if nivel > anterior and indice <= indice_anterior and indice_anterior < topo:
        return indice_anterior + 1
    if nivel < anterior and indice_anterior > 0 and indice >= indice_anterior:
        return indice_anterior - 1
    if anterior - nivel == 5 and indice < indice_anterior - 1 and indice_anterior > 0:
        return indice_anterior - 1
    return indice


def _pedido_lista(texto: str) -> bool:
    from core.skills.catalogo_tv import pedido_de_lista

    return pedido_de_lista(texto)


def _pedido_canal(texto: str) -> dict | None:
    """Número ou nome: 'canal 12' e 'ir para o canal cinemax'."""
    if _tela_do_pc(texto):
        return None
    if any(p in texto for p in (
        "canal mais", "canal menos", "canal acima", "canal abaixo",
        "proximo canal", "canal anterior",
    )):
        return None
    if re.search(r"\b(?:qual|que)\s+canal\b", texto) or "canal atual" in texto or "canal esta" in texto:
        return {"intent": "tvbox", "parametros": {"acao": "canal_atual"}}
    if any(p in texto for p in ("copia da tv", "copiar a tv", "atualizar os canais", "atualiza os canais", "atualizar catalogo")):
        return {"intent": "tvbox", "parametros": {"acao": "copiar_tv"}}
    numero = re.search(r"\bcanal\b(?:\s+[a-z]+){0,4}\s+(\d{1,4})\b", texto)
    if numero:
        return {"intent": "tvbox", "parametros": {"acao": "canal", "valor": numero.group(1)}}
    if not re.search(r"\bcanal\b", texto):
        return None
    nome = re.sub(r"^.*\bcanal\b", "", texto).strip()
    nome = re.sub(r"^(?:para|pro|pra|no|na|o|a|do|da|de)\s+", "", nome).strip()
    nome = re.sub(r"\b(?:na tv box|na tv|tv box|por favor)\b", "", nome).strip(" .,")
    if len(nome) < 2:
        return {"intent": "tvbox", "parametros": {"acao": "canal_atual"}}
    return {"intent": "tvbox", "parametros": {"acao": "canal", "valor": nome}}


def _pedido_casa(texto: str) -> dict | None:
    """Pergunta sobre som, imagem ou horário. A resposta sai da Casa, sem varrer a grade."""
    if _tela_do_pc(texto):
        return None
    if re.search(r"\b(?:qual|quanto)\b", texto) and re.search(r"\b(?:volume|som)\b", texto):
        return {"intent": "tvbox", "parametros": {"acao": "som_atual"}}
    if re.search(r"\b(?:imagem|tela)\b", texto) and re.search(r"\b(?:acesa|apagada|ligada|desligada)\b", texto):
        return {"intent": "tvbox", "parametros": {"acao": "aparelho"}}
    if re.search(r"\b(?:agend\w*|horario)\b", texto) and re.search(r"\b(?:deslig\w*|apag\w*)\b", texto):
        return {"intent": "tvbox", "parametros": {"acao": "aparelho"}}
    return None


def _pedido_volume(texto: str) -> dict | None:
    """'volume 40' usa o número digitado. O % não entra na conta."""
    if _tela_do_pc(texto):
        return None
    if not re.search(r"\b(?:volume|som)\b", texto):
        return None
    if any(p in texto for p in ("maximo", "no talo", "minimo", "mudo", "mutar", "muda", "mute")):
        return None
    achado = re.search(r"(\d{1,3})", texto)
    if not achado:
        return None
    numero = _degrau(int(achado.group(1)))
    return {
        "intent": "tvbox",
        "parametros": {"acao": "volume_set", "valor": str(numero)},
    }


def _ajeita_comando(texto: str) -> str:
    c = _sem_acento(texto)
    c = re.sub(r"\bvolum\b", "volume", c)
    c = re.sub(r"\bmute\b", "mudo", c)
    c = re.sub(r"\bmutem\b", "mudo", c)
    c = re.sub(
        r"^(?:preciso que|quero que|pode|poderia|por favor|faz favor)[\s,]+",
        "",
        c,
    )
    c = re.sub(r"\boo\b", "o", c)
    return c.strip()


def interpretar_tvbox(texto: str) -> dict | None:
    """Devolve a intent se a frase for um comando da TV box. None se for outra coisa."""
    c = _ajeita_comando(texto)
    # Microfone é da Viviane, não da TV — nunca vira comando da caixa.
    if re.search(r"\b(?:microfone|mic)\b", c):
        return None
    agenda = _pedido_agenda(c)
    if agenda:
        return agenda
    if _pedido_lista(c):
        return {"intent": "tvbox", "parametros": {"acao": "listar_canais"}}
    from core.skills.catalogo_tv import entender_canal, entender_favorito

    favorito = entender_favorito(c)
    if favorito:
        return {"intent": "tvbox", "parametros": favorito}
    lido = entender_canal(c)
    if lido:
        return {"intent": "tvbox", "parametros": lido}
    canal = _pedido_canal(c)
    if canal:
        return canal
    casa = _pedido_casa(c)
    if casa:
        return casa
    volume = _pedido_volume(c)
    if volume:
        return volume
    if _pedido_pausa(c):
        return {"intent": "tvbox", "parametros": {"acao": "play"}}
    rolagem = _pedido_scroll(c)
    if rolagem:
        return rolagem
    midia = _pedido_midia(c)
    if midia:
        return midia
    if not _tela_do_pc(c) and _pede_para_ver(c):
        return {"intent": "tvbox", "parametros": {"acao": "ver_tela"}}
    video = _pedido_video(c)
    if video and not fala_da_tv(c):
        titulo, cheia = video
        params: dict = {"acao": "tocar", "valor": titulo}
        if cheia:
            params["tela_cheia"] = True
        onde = _onde_pedido(c)
        if onde:
            params["onde"] = onde
        return {"intent": "tvbox", "parametros": params}
    controle = _controle_da_tela(c)
    if controle:
        params = {"acao": controle}
        vezes = _vezes(c)
        if vezes > 1:
            params["vezes"] = vezes
        return {"intent": "tvbox", "parametros": params}
    if not fala_da_tv(c):
        return None
    if _pede_para_ver(c):
        return {"intent": "tvbox", "parametros": {"acao": "ver_tela"}}
    if video:
        titulo, cheia = video
        params = {"acao": "tocar", "valor": titulo}
        if cheia:
            params["tela_cheia"] = True
        onde = _onde_pedido(c)
        if onde:
            params["onde"] = onde
        return {"intent": "tvbox", "parametros": params}
    vezes = _vezes(c)
    valor = ""
    if any(p in c for p in ("fixar", "fixa", "somente a aba", "so a aba")) and "youtube" in c:
        acao = "fixar_youtube"
    elif "youtube" in c and ("brave" in c or "navegador" in c):
        acao = "youtube_brave"
    else:
        numero = re.search(r"(?:digitar|digite|teclar|numero|canal)\s+(\d{1,6})", c)
        canal_sem_numero = any(p in c for p in (
            "canal mais", "canal menos", "canal acima", "canal abaixo", "proximo canal", "canal anterior",
        ))
        if numero and not canal_sem_numero:
            acao = "digitar"
            valor = numero.group(1)
        else:
            acao = ""
            for frases, nome in _ACOES:
                if any(_contem(c, frase) for frase in frases):
                    acao = nome
                    break
            if not acao:
                if "?" in c or any(p in c for p in ("consegue", "voce sabe", "como faco")):
                    return None
                return {"intent": "tvbox", "parametros": {"acao": "conectado"}}
    params: dict = {"acao": acao}
    if vezes > 1 and acao in _TECLAS:
        params["vezes"] = vezes
    if valor:
        params["valor"] = valor
    return {"intent": "tvbox", "parametros": params}


def achar_adb() -> str:
    marcado = os.environ.get("ADB_PATH", "").strip()
    if marcado and Path(marcado).exists():
        return marcado
    local = Path(os.environ.get("LOCALAPPDATA", "")) / "Android" / "Sdk" / "platform-tools" / "adb.exe"
    if local.exists():
        return str(local)
    return "adb"


def _arquivo_host() -> Path:
    from core.skills.catalogo_tv import arquivo_catalogo

    return arquivo_catalogo().with_name("host.json")


def _candidatos_host(preferido: str | None = None) -> list[str]:
    """Ordem: cache → TVBOX_HOST → lista fixa da casa."""
    vistos: list[str] = []
    for bruto in (
        preferido,
        settings.tvbox_host,
        *(p.strip() for p in os.environ.get("TVBOX_HOSTS", "192.168.2.114,192.168.2.103,192.168.2.100").split(",")),
    ):
        ip = (bruto or "").strip()
        if ip and ip not in vistos:
            vistos.append(ip)
    try:
        dados = json.loads(_arquivo_host().read_text(encoding="utf-8"))
        cache = str((dados or {}).get("host") or "").strip()
        if cache:
            vistos = [cache] + [h for h in vistos if h != cache]
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        pass
    return vistos


def _guardar_host(host: str) -> None:
    caminho = _arquivo_host()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps({"host": host}, ensure_ascii=False), encoding="utf-8")


class TvBox:
    def __init__(self, host: str | None = None, port: int | None = None, executar=None):
        self.port = int(port or settings.tvbox_port)
        self._executar = executar
        self._falhas = 0
        inicial = host or settings.tvbox_host
        if host is None:
            try:
                dados = json.loads(_arquivo_host().read_text(encoding="utf-8"))
                cache = str((dados or {}).get("host") or "").strip()
                if cache:
                    inicial = cache
            except (OSError, json.JSONDecodeError, TypeError, ValueError):
                pass
        self.host = inicial
        self.serial = f"{self.host}:{self.port}"

    def _adb(self, *args: str, timeout: int = 25) -> tuple[int, str]:
        if self._executar is not None:
            return self._executar(list(args))
        cmd = [achar_adb(), *args]
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace",
                creationflags=_SEM_JANELA,
            )
        except FileNotFoundError:
            return 1, "adb não encontrado"
        except subprocess.TimeoutExpired:
            return 1, "a tv box demorou demais para responder"
        return proc.returncode, ((proc.stdout or "") + (proc.stderr or "")).strip()

    def _aplicar_host(self, host: str) -> None:
        self.host = host
        self.serial = f"{self.host}:{self.port}"

    def resolver_host(self, *, forcar: bool = False) -> str:
        """Achou a RPC Plus na rede (preferindo cabo). Grava o IP em host.json."""
        if not forcar and self._ligada():
            return self.host
        vivos: list[tuple[str, str, bool]] = []  # host, modelo, tem eth0
        for ip in _candidatos_host(self.host):
            serial = f"{ip}:{self.port}"
            self._adb("connect", serial, timeout=8)
            _, estado = self._adb("-s", serial, "get-state", timeout=8)
            if "device" not in estado or "offline" in estado:
                continue
            modelo = self._adb("-s", serial, "shell", "getprop ro.product.model", timeout=8)[1].strip()
            ifaces = self._adb("-s", serial, "shell", "ip -o -4 addr show", timeout=8)[1]
            tem_eth = "eth0" in ifaces and ip in ifaces
            vivos.append((ip, modelo, tem_eth))
        if not vivos:
            self._falhas += 1
            return self.host
        vivos.sort(key=lambda item: (0 if "rpc" in item[1].lower() else 1, 0 if item[2] else 1, item[0]))
        escolhido = vivos[0][0]
        self._aplicar_host(escolhido)
        _guardar_host(escolhido)
        self._falhas = 0
        return escolhido

    def conectar(self) -> str:
        """Mantém a sessão. Se já está em device, não reconecta."""
        if self._ligada():
            self._falhas = 0
            return "conectada"
        if self._falhas >= 2:
            self.resolver_host(forcar=True)
        _, saida = self._adb("connect", self.serial)
        if self._ligada():
            self._falhas = 0
            _guardar_host(self.host)
            return saida or "conectada"
        self._falhas += 1
        if self._falhas >= 2:
            achado = self.resolver_host(forcar=True)
            if self._ligada():
                return f"reconectada em {achado}"
        return saida or "sem resposta"

    def shell(self, comando: str) -> str:
        _, saida = self._adb("-s", self.serial, "shell", comando)
        return saida

    def _toque(self, x: int, y: int) -> None:
        self.shell(f"input tap {x} {y}")

    def _tecla(self, codigo: int | str, vezes: int = 1) -> None:
        vezes = max(1, min(int(vezes or 1), 20))
        for _ in range(vezes):
            self.shell(f"input keyevent {codigo}")

    def minimizar(self) -> str:
        """Sai da tela cheia do que está passando, sem voltar a página."""
        self._tecla(224)
        if self._tocar_controles((
            "Sair da tela cheia", "Minimizar", "Minimize",
            "Exit full screen", "Sair do ecrã inteiro",
        )):
            return "Minimizei a tela na TV."
        self._tecla(111)
        return "Minimizei a tela na TV."

    def expandir(self) -> str:
        """Põe em tela cheia o vídeo que está na TV."""
        self._tecla(224)
        if self._tocar_controles(("Tela cheia", "Ecrã inteiro", "Full screen", "Fullscreen")):
            return "Coloquei em tela cheia na TV."
        pacote = self._pacote_aberto()
        if "youtube.tv" in pacote:
            return "O YouTube do aparelho já usa a tela da TV."
        self._colocar_tela_cheia("brave")
        return "Coloquei em tela cheia na TV."

    def avancar(self, vezes: int = 1) -> str:
        """No vídeo, adianta. Na página, vai para a frente."""
        vezes = max(1, min(int(vezes or 1), 20))
        self._tecla(224)
        if self._reproduzindo():
            self._tecla(90, vezes)
            return "Adiantei o vídeo na TV."
        if self._tocar_controles(("Avançar",)):
            return "Avancei na TV."
        self._tecla(125, vezes)
        return "Avancei na TV."

    def recarregar(self) -> str:
        self._tecla(224)
        if self._tocar_controles(("Recarregar", "Atualizar")):
            return "Recarreguei a página na TV."
        return "Não vi o botão de recarregar na tela da TV."

    def _ler_volume(self) -> tuple[int, int]:
        saida = self.shell("media volume --stream 3 --get")
        achado = re.search(r"volume is (\d+) in range \[\d+\.\.(\d+)\]", saida)
        if not achado:
            return 0, 15
        return int(achado.group(1)), int(achado.group(2))

    def definir_volume(self, percent: int) -> str:
        """De 0 a 100, de 5 em 5. 0 é mudo. Cada passo mexe no som da caixa."""
        percent = _degrau(percent)
        indice_lido, topo = self._ler_volume()
        base_nivel, base_indice = self._base_do_volume(indice_lido, topo)
        indice = indice_do_passo(percent, topo, base_nivel, base_indice)
        self._tecla(224)
        self.shell(f"media volume --stream 3 --set {indice}")
        self._guardar_nivel(percent, indice)
        from core.skills.casa import anotar_som

        anotar_som(percent)
        if percent == 0:
            return "Volume da TV em 0, no mudo."
        return f"Volume da TV em {percent}."

    def ajustar_volume(self, delta: int) -> str:
        return self.definir_volume(self._nivel_atual() + delta)

    def _arquivo_nivel(self) -> Path:
        from core.skills.catalogo_tv import arquivo_catalogo

        return arquivo_catalogo().with_name("volume.json")

    def _volume_no_arquivo(self) -> tuple[int, int | None] | None:
        caminho = self._arquivo_nivel()
        if not caminho.exists():
            return None
        try:
            dados = json.loads(caminho.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            return None
        if not isinstance(dados, dict) or "nivel" not in dados:
            return None
        indice = dados.get("indice")
        try:
            guardado = int(indice) if indice is not None else None
        except (TypeError, ValueError):
            guardado = None
        return _degrau(int(dados["nivel"])), guardado

    def _guardar_nivel(self, nivel: int, indice: int | None = None) -> None:
        caminho = self._arquivo_nivel()
        caminho.parent.mkdir(parents=True, exist_ok=True)
        dados: dict = {"nivel": _degrau(nivel)}
        if indice is not None:
            dados["indice"] = int(indice)
        caminho.write_text(json.dumps(dados), encoding="utf-8")

    def _base_do_volume(self, indice_lido: int, topo: int) -> tuple[int, int]:
        guardado = self._volume_no_arquivo()
        if guardado is not None:
            nivel, indice_salvo = guardado
            if indice_salvo == indice_lido or (
                indice_salvo is None and indice_do_percent(nivel, topo) == indice_lido
            ):
                return nivel, indice_lido
        return percent_do_indice(indice_lido, topo), indice_lido

    def _nivel_atual(self) -> int:
        indice, topo = self._ler_volume()
        nivel, _ = self._base_do_volume(indice, topo)
        return nivel

    def ir_canal(self, valor: str) -> str:
        """Abre a grade do Stone TV e entra no canal pedido."""
        nome = str(valor or "").strip()
        if nome.isdigit():
            from core.skills.catalogo_tv import carregar

            canais = carregar().get("canais") or []
            numero = int(nome)
            if not canais:
                return "Ainda não tenho a lista de canais da TV."
            if 1 <= numero <= len(canais):
                nome = canais[numero - 1]
            else:
                return f"A lista vai de 1 a {len(canais)}. Diga o número ou o nome."
        from core.skills.catalogo_tv import carregar, casar_canal

        copia = carregar()
        oficial = casar_canal(nome, copia.get("canais") or []) or nome
        if not oficial:
            return self.ler_canal_atual()
        return self._abrir_na_grade(oficial, copia.get("canais") or [])

    def ler_canal_atual(self) -> str:
        xml = self._abrir_grade()
        from core.skills.catalogo_tv import canais_visiveis

        visiveis = canais_visiveis(xml)
        atual = next((item["nome"] for item in visiveis if item["focado"]), "")
        if not atual and visiveis:
            atual = visiveis[0]["nome"]
        if atual:
            from core.skills.casa import anotar_canal

            anotar_canal(atual)
            from core.skills.catalogo_tv import nome_falado

            return f"O canal na tela é {nome_falado(atual)}."
        return "Não consegui ler o canal na tela da TV."

    def copiar_para_o_pc(self) -> str:
        from core.skills.catalogo_tv import copiar_da_caixa

        dados = copiar_da_caixa(self)
        return (
            f"Copiei {len(dados.get('canais') or [])} canais e "
            f"{len(dados.get('apps') or [])} aplicativos da TV box para este computador."
        )

    def _teclar_numero(self, valor: str) -> str:
        digitos = [c for c in str(valor) if c.isdigit()][:4]
        if not digitos:
            return "Diga o número do canal."
        self._tecla(224)
        for digito in digitos:
            self._tecla(7 + int(digito))
            time.sleep(0.12)
        time.sleep(0.25)
        self._tecla(23)
        return f"Mudei para o canal {''.join(digitos)} na TV."

    def _abrir_grade(self) -> str:
        xml = self._ui()
        if "recyclerCanais" in xml:
            return xml
        self._tecla(224)
        time.sleep(0.3)
        if "stonetv" not in self._pacote_aberto():
            self._abrir_pacote("com.gnet.stonetv", "Stone TV")
            time.sleep(2)
        self._tecla(23)
        time.sleep(0.8)
        xml = self._ui()
        if "recyclerCanais" not in xml:
            self._tecla(23)
            time.sleep(0.8)
            xml = self._ui()
        return xml

    def _rolar_grade(self, direcao: str, curto: bool = False) -> None:
        if curto and direcao == "sobe":
            self.shell("input swipe 1068 180 1068 370 280")
        elif curto:
            self.shell("input swipe 1068 560 1068 370 280")
        elif direcao == "sobe":
            self.shell("input swipe 1068 180 1068 560 280")
        else:
            self.shell("input swipe 1068 560 1068 180 280")

    def _abrir_na_grade(self, oficial: str, ordem: list[str]) -> str:
        from core.skills.catalogo_tv import canais_visiveis, cruzou_o_alvo, indice, nome_falado, pulos_ate

        falado = nome_falado(oficial)
        xml = self._abrir_grade()
        pagina: tuple[str, ...] = ()
        fino = False
        for _ in range(12):
            visiveis = canais_visiveis(xml)
            if self._entrar_no_item(oficial, visiveis):
                from core.skills.casa import anotar_canal

                anotar_canal(oficial)
                return f"Troquei para o canal {falado}."
            nomes = tuple(item["nome"] for item in visiveis)
            if not nomes or nomes == pagina:
                break
            if pagina and cruzou_o_alvo(list(pagina), list(nomes), oficial, ordem):
                fino = True
                voltar = "sobe" if indice(nomes[0], ordem) > indice(oficial, ordem) else "desce"
                self._rolar_grade(voltar, curto=True)
                time.sleep(0.35)
                pagina = nomes
                xml = self._ui()
                continue
            pagina = nomes
            pulo = pulos_ate(list(nomes), oficial, ordem, fino)
            if pulo is None:
                break
            direcao, vezes, curto = pulo
            for _ in range(vezes):
                self._rolar_grade(direcao, curto)
                time.sleep(0.22)
            time.sleep(0.35)
            xml = self._ui()
        return f"Não achei o canal {falado} na tela da TV."

    def _entrar_no_item(self, oficial: str, visiveis: list[dict]) -> bool:
        item = self._item_do_nome(oficial, visiveis)
        if not item:
            return False
        if not item["focado"]:
            self._toque(item["x"], item["y"])
            time.sleep(0.5)
        self._tecla(23)
        time.sleep(0.6)
        return True

    def _item_do_nome(self, oficial: str, visiveis: list[dict]) -> dict | None:
        from core.skills.catalogo_tv import nome_canal

        chave = nome_canal(oficial)
        if not chave:
            return None
        return next((item for item in visiveis if nome_canal(item["nome"]) == chave), None)

    def ativar_som(self) -> str:
        indice, topo = self._ler_volume()
        if percent_do_indice(indice, topo) == 0:
            return self.definir_volume(50)
        return f"O volume da TV já está em {percent_do_indice(indice, topo)}."

    def _reproduzindo(self) -> bool:
        saida = self.shell("dumpsys media_session")
        return "state=3" in saida or "state=2" in saida

    def _tocar_controles(self, rotulos: tuple[str, ...]) -> bool:
        if self._tocar_um(self._ui(), rotulos):
            return True
        self._toque(640, 360)
        time.sleep(0.4)
        return self._tocar_um(self._ui(), rotulos)

    def _tocar_um(self, xml: str, rotulos: tuple[str, ...]) -> bool:
        for rotulo, bounds in nos_da_tela(xml):
            chave = _sem_acento(rotulo)
            for texto in rotulos:
                alvo = _sem_acento(texto)
                if "sair" in chave and "sair" not in alvo:
                    continue
                if chave == alvo or alvo in chave:
                    x1, y1, x2, y2 = bounds
                    self._toque((x1 + x2) // 2, (y1 + y2) // 2)
                    return True
        return False

    def _rolar(self, acao: str, vezes: int = 1) -> None:
        """A tecla de página não move o site. O dedo arrasta a página."""
        vezes = max(1, min(int(vezes or 1), 20))
        self._tecla(224)
        for _ in range(vezes):
            if acao == "pagina_acima":
                self.shell("input swipe 640 220 640 560 280")
            else:
                self.shell("input swipe 640 560 640 180 280")
            time.sleep(0.4)

    def executar(self, acao: str, vezes: int = 1, valor: str = "", tela_cheia: bool = False, onde: str = "") -> str:
        if acao == "favoritar_canal":
            from core.skills.catalogo_tv import adicionar_favorito

            return adicionar_favorito(valor)
        if acao == "desfavoritar_canal":
            from core.skills.catalogo_tv import remover_favorito

            return remover_favorito(valor)
        if acao == "listar_favoritos":
            from core.skills.catalogo_tv import texto_dos_favoritos

            return texto_dos_favoritos()
        if acao == "agendar":
            from core.skills.agenda_tv import marcar

            return marcar(onde or "apagar", int(valor or "0"))
        if acao == "cancelar_agenda":
            from core.skills.agenda_tv import cancelar

            return cancelar()
        self.conectar()
        if acao == "ver_tela":
            return self.ver_tela()
        if acao == "tocar":
            return self.tocar(valor, tela_cheia=tela_cheia, onde=onde)
        if acao in _PACOTES:
            pacote, nome = _PACOTES[acao]
            return self._abrir_pacote(pacote, nome)
        if acao == "digitar":
            return self.digitar(valor)
        if acao == "power":
            return self.power()
        if acao == "print_tela":
            return self.print_tela()
        if acao == "play_visivel":
            return self.play_visivel()
        if acao == "minimizar":
            return self.minimizar()
        if acao == "expandir":
            return self.expandir()
        if acao == "avancar":
            return self.avancar(vezes)
        if acao == "recarregar":
            return self.recarregar()
        if acao == "canal":
            return self.ir_canal(valor)
        if acao == "listar_canais":
            from core.skills.catalogo_tv import abrir_escolha, texto_da_lista

            abrir_escolha()
            return texto_da_lista()
        if acao == "canal_atual":
            from core.skills.casa import falar_agora

            dito = falar_agora()
            if dito:
                return dito
            return self.ler_canal_atual()
        if acao == "som_atual":
            from core.skills.casa import anotar_som, falar_som

            dito = falar_som()
            if dito:
                return dito
            nivel = self._nivel_atual()
            anotar_som(nivel)
            return falar_som()
        if acao == "aparelho":
            from core.skills.casa import falar_aparelho

            return falar_aparelho()
        if acao == "copiar_tv":
            return self.copiar_para_o_pc()
        if acao == "volume_set":
            return self.definir_volume(int(valor or "0"))
        if acao == "volume_max":
            return self.definir_volume(100)
        if acao == "volume_min" or acao == "mudo":
            return self.definir_volume(0)
        if acao == "ativar_som":
            return self.ativar_som()
        if acao in ("canal_mais", "canal_menos"):
            from core.skills.casa import esquecer_agora

            esquecer_agora()
        if acao in ("volume_mais", "volume_menos"):
            passo = 5 * max(1, vezes)
            return self.ajustar_volume(passo if acao == "volume_mais" else -passo)
        if acao in ("pagina_abaixo", "pagina_acima"):
            self._rolar(acao, vezes)
            fala = _FALA.get(acao, acao)
            if vezes > 1:
                return f"Rolei {fala} {vezes} vezes na TV box."
            return f"Rolei {fala} na TV box."
        if acao in _TECLAS:
            self._tecla(224)
            self._tecla(_TECLAS[acao], vezes)
            fala = _FALA.get(acao, acao)
            if vezes > 1:
                return f"Apertei {fala} {vezes} vezes na TV box."
            return f"Apertei {fala} na TV box."
        if acao == "conectado":
            self.conectar()
            return "Conectada na TV box. Manda o comando que eu executo aí."
        metodo = {
            "status": self.status,
            "acender": self.acender,
            "apagar": self.apagar,
            "desligar": self.desligar,
            "reiniciar": self.reiniciar,
            "youtube": self.youtube,
            "inicio_youtube": self.inicio_youtube,
            "brave": self.brave,
            "youtube_brave": self.youtube_no_brave,
            "escuro": self.escuro,
            "claro": self.claro,
            "fixar_youtube": self.fixar_youtube,
            "memoria": self.memoria,
            "armazenamento": self.armazenamento,
        }.get(acao)
        if metodo is None:
            self.conectar()
            return "Estou conectada na TV box, mas não reconheci esse comando."
        try:
            return metodo()
        except Exception as exc:
            log.warning("TV box %s: %s", acao, exc)
            return "Não consegui falar com a TV box."

    def _ligada(self) -> bool:
        _, saida = self._adb("-s", self.serial, "get-state")
        return "device" in saida and "offline" not in saida

    def status(self) -> str:
        self.conectar()
        if not self._ligada():
            return "A TV box não respondeu. Se ela estiver desligada de vez, só o controle físico liga."
        modelo = self.shell("getprop ro.product.model").strip() or "RPC Plus"
        return f"A TV box {modelo} está ligada em {self.host}."

    def acender(self) -> str:
        if not self._ligada():
            return "A TV box não respondeu. Desligada de vez, só o controle físico liga."
        self.shell(f"echo 0 | su 0 tee {_AVMUTE} >/dev/null")
        self._tecla(224)
        from core.skills.casa import anotar_imagem

        anotar_imagem("acesa")
        return "Acendi a tela da TV box."

    def apagar(self) -> str:
        if not self._ligada():
            return "A TV box já não está respondendo na rede."
        self.shell(f"echo 1 | su 0 tee {_AVMUTE} >/dev/null")
        from core.skills.casa import anotar_imagem

        anotar_imagem("apagada")
        return "Apaguei a imagem da TV box. O aparelho continua ligado na rede."

    def desligar(self) -> str:
        if not self._ligada():
            return "A TV box já não está respondendo na rede."
        self.shell("reboot -p")
        from core.skills.casa import anotar_imagem

        anotar_imagem("desligada")
        return "Desliguei a TV box. Por essa rede não consigo ligar de novo; o controle físico liga."

    def reiniciar(self) -> str:
        if not self._ligada():
            return "A TV box não respondeu para reiniciar."
        self.shell("reboot")
        return "Reiniciei a TV box. Ela volta sozinha em cerca de um minuto."

    def youtube(self) -> str:
        self._tecla(224)
        self.shell(f"am start -n {_YOUTUBE}")
        from core.skills.casa import anotar_app

        anotar_app("YouTube")
        return "Abri o YouTube na TV box."

    def brave(self) -> str:
        self._tecla(224)
        self.shell(f"am start -n {_BRAVE}")
        from core.skills.casa import anotar_app

        anotar_app("Brave")
        return "Abri o Brave na TV box."

    def inicio_youtube(self) -> str:
        pacote = self._pacote_aberto()
        if "brave" in pacote or "chrome" in pacote:
            self.youtube_no_brave()
            return "Voltei para o início do YouTube no Brave da TV."
        self.youtube()
        return "Voltei para o início do YouTube do aparelho."

    def youtube_no_brave(self) -> str:
        self._tecla(224)
        self.shell(
            f"am start -a android.intent.action.VIEW -d {_YOUTUBE_URL} -n {_BRAVE}"
        )
        from core.skills.casa import anotar_app

        anotar_app("YouTube no Brave")
        return "Abri o YouTube no Brave da TV box."

    def escuro(self) -> str:
        self.shell("settings put secure ui_night_mode 2")
        self.youtube_no_brave()
        return "Deixei a TV box no modo escuro e abri o YouTube no Brave."

    def claro(self) -> str:
        self.shell("settings put secure ui_night_mode 1")
        return "Passei o tema do sistema da TV box para claro."

    def memoria(self) -> str:
        texto = self.shell("cat /proc/meminfo")
        total = _kb(texto, "MemTotal")
        livre = _kb(texto, "MemAvailable")
        if not total:
            return "Não consegui ler a memória da TV box."
        frase = f"A TV box tem {_gb(total)} de memória RAM."
        if livre:
            frase += f" Agora há cerca de {livre // 1024} MB livres."
        return frase

    def armazenamento(self) -> str:
        texto = self.shell("df -h /data")
        linha = next((ln for ln in texto.splitlines() if ln.startswith("/dev")), "")
        partes = linha.split()
        if len(partes) < 4:
            return "Não consegui ler o armazenamento da TV box."
        return (
            f"O chip da TV box é de 8 GB. Para aplicativos e arquivos há {partes[1]}, "
            f"com {partes[3]} livres."
        )

    def power(self) -> str:
        """O botão vermelho do controle. Não uso o power de verdade: ele apaga a rede."""
        if not self._ligada():
            return "A TV box não respondeu. Desligada de vez, só o controle físico liga."
        estado = self.shell(f"cat {_AVMUTE}").strip()
        if estado == "1":
            return self.acender()
        return self.apagar()

    def digitar(self, valor: str) -> str:
        digitos = [c for c in str(valor) if c.isdigit()][:6]
        if not digitos:
            return "Diga o número para eu teclar na TV box."
        for digito in digitos:
            self._tecla(str(7 + int(digito)))
        return f"Digitei {''.join(digitos)} na TV box."

    def print_tela(self) -> str:
        self.shell("screencap -p /sdcard/viviane-tv.png")
        return "Tirei um print da TV box."

    def ver_tela(self) -> str:
        self._tecla(224)
        pacote = self._pacote_aberto()
        linhas = self._ler_tela()
        qual = qual_youtube(pacote, linhas)
        titulos = _titulos_visiveis(linhas)
        nome = _NOME_YOUTUBE[qual]
        if qual == "aplicativo" and not titulos:
            return "Na TV está o YouTube do aparelho, com o vídeo ocupando a tela."
        if not titulos:
            return "A TV está ligada, mas não consegui ler o que está na tela."
        lista = "; ".join(titulos[:8])
        if qual in ("brave", "aplicativo"):
            return f"Na TV está o {nome}. Eu vejo: {lista}."
        return f"Na tela da TV eu vejo: {lista}."

    def play_visivel(self) -> str:
        """Lê os vídeos da tela da TV e abre o primeiro em tela cheia."""
        self._tecla(224)
        pacote = self._pacote_aberto()
        linhas = self._ler_tela()
        qual = qual_youtube(pacote, linhas)
        videos = _videos_na_tela(linhas)
        if not videos:
            if qual == "aplicativo":
                return "Na TV está o YouTube do aparelho, com o vídeo ocupando a tela."
            return "Não vi um vídeo na tela da TV para dar play."
        titulo = videos[0]
        alvo = achar_na_tela(linhas, titulo)
        if alvo is None:
            return f"Vi {titulo} na TV, mas não consegui tocar nele."
        self._toque(int(alvo["x"]), int(alvo["y"]))
        time.sleep(3)
        destino = qual if qual in ("brave", "aplicativo") else "brave"
        self._colocar_tela_cheia(destino)
        vistos = "; ".join(videos[:3])
        return f"Na tela eu vi: {vistos}. Abri {titulo} em tela cheia."

    def tocar(self, titulo: str, tela_cheia: bool = False, onde: str = "") -> str:
        titulo = titulo.strip()
        if not titulo:
            return "Diga o que eu devo passar na TV."
        self._tecla(224)
        pacote = self._pacote_aberto()
        linhas = self._ler_tela()
        alvo = achar_na_tela(linhas, titulo)
        if alvo is not None and not (onde and onde != qual_youtube(pacote, linhas)):
            self._toque(int(alvo["x"]), int(alvo["y"]))
            time.sleep(2)
            if tela_cheia:
                self._colocar_tela_cheia(onde or qual_youtube(pacote, linhas))
                return f"Abri {titulo} na TV, em tela cheia."
            return f"Abri {titulo} na TV."
        atual = qual_youtube(pacote, linhas)
        if "brave" in pacote or "chrome" in pacote:
            atual = "brave"
        elif "youtube" in pacote:
            atual = "aplicativo"
        destino = onde or (atual if atual in ("brave", "aplicativo") else "")
        if destino not in ("brave", "aplicativo"):
            return (
                "Tem o YouTube no Brave e o YouTube do aparelho. "
                "Diga em qual dos dois."
            )
        nome = _NOME_YOUTUBE[destino]
        alvo = achar_na_tela(linhas, titulo)
        if alvo is None or (onde and onde != atual and atual in ("brave", "aplicativo")):
            self._buscar_youtube(titulo, destino)
            time.sleep(3)
            linhas = self._ler_tela()
            alvo = achar_na_tela(linhas, titulo)
        if alvo is None:
            return f"Não encontrei {titulo} no {nome}."
        self._toque(int(alvo["x"]), int(alvo["y"]))
        time.sleep(4)
        if tela_cheia:
            self._colocar_tela_cheia(destino)
            return f"Abri {titulo} no {nome}, em tela cheia."
        return f"Abri {titulo} no {nome}."

    def _buscar_youtube(self, titulo: str, onde: str) -> None:
        from urllib.parse import quote

        consulta = quote(titulo)
        if onde == "aplicativo":
            url = "https://www.youtube.com/results?search_query=" + consulta
            atividade = _YOUTUBE
        else:
            url = "https://m.youtube.com/results?search_query=" + consulta
            atividade = _BRAVE
        self.shell(f'am start -a android.intent.action.VIEW -d "{url}" -n {atividade}')

    def _colocar_tela_cheia(self, onde: str) -> None:
        if onde == "aplicativo":
            return
        time.sleep(1)
        self._toque(320, 220)
        time.sleep(0.6)
        xml = self._ui()
        for rotulo in ("Tela cheia", "tela cheia", "Ecrã inteiro", "Full screen", "Fullscreen"):
            if _tocar_rotulo(self, xml, rotulo):
                return
        self._tecla(34)

    def _pacote_aberto(self) -> str:
        saida = self.shell("dumpsys activity activities")
        achado = re.search(r"mResumedActivity:.*? ([A-Za-z0-9_.]+)/", saida)
        return achado.group(1) if achado else ""

    def _ler_tela(self) -> list[dict]:
        """Primeiro a árvore da própria tela (arquivo, botão, título). A foto só completa o que ela não diz."""
        linhas = linhas_da_interface(self._ui())
        if len(linhas) >= 4 and not _so_moldura(linhas):
            return linhas
        remoto = "/sdcard/viviane-tv.png"
        self.shell(f"screencap -p {remoto}")
        destino = Path(tempfile.gettempdir()) / "viviane-tv.png"
        self._adb("-s", self.serial, "pull", remoto, str(destino))
        if not destino.exists():
            return linhas
        vistas = {_sem_acento(item["t"]) for item in linhas}
        for item in ler_ocr(destino):
            if _sem_acento(str(item.get("t", ""))) not in vistas:
                linhas.append(item)
        return linhas

    def _abrir_pacote(self, pacote: str, nome: str) -> str:
        self._tecla(224)
        saida = self.shell(f"monkey -p {pacote} -c android.intent.category.LAUNCHER 1")
        if "No activities found" in saida or "aborted" in saida.lower():
            return f"Não achei o {nome} na TV box."
        if nome.lower() not in ("stone tv", "stonetv"):
            from core.skills.casa import anotar_app

            anotar_app(nome)
        return f"Abri o {nome} na TV box."

    def fixar_youtube(self) -> str:
        self.youtube_no_brave()
        xml = self._ui()
        if "Fixar guia" in xml:
            self._tocar_texto(xml, "Fixar guia")
            return "Deixei só a aba do YouTube e fixei ela no Brave."
        if _guias(xml) == 1:
            self.shell("input swipe 120 18 120 18 900")
            xml = self._ui()
            if "Fixar guia" in xml:
                self._tocar_texto(xml, "Fixar guia")
                return "A aba do YouTube está fixada no Brave."
            return "O YouTube já é a única aba do Brave."
        return "Abri o YouTube no Brave. A aba fixa continua sendo essa."

    def _ui(self) -> str:
        self.shell("uiautomator dump /sdcard/viviane-ui.xml")
        return self.shell("cat /sdcard/viviane-ui.xml")

    def _tocar_texto(self, xml: str, texto: str) -> bool:
        for rotulo, caixa in nos_da_tela(xml):
            if rotulo == texto:
                x1, y1, x2, y2 = caixa
                self._toque((x1 + x2) // 2, (y1 + y2) // 2)
                return True
        return False


def ler_ocr(caminho: Path) -> list[dict]:
    script = Path(__file__).with_name("ler_tela.ps1")
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Path", str(caminho)],
            capture_output=True, text=True, timeout=40, encoding="utf-8", errors="replace",
            creationflags=_SEM_JANELA,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return []
    bruto = (proc.stdout or "").strip()
    if not bruto:
        return []
    try:
        dados = json.loads(bruto)
    except json.JSONDecodeError:
        return []
    if isinstance(dados, dict):
        dados = [dados]
    return [item for item in dados if isinstance(item, dict) and item.get("t")]


def achar_na_tela(linhas: list[dict], pedido: str) -> dict | None:
    palavras = [p for p in _sem_acento(pedido).replace("-", " ").split() if len(p) > 2]
    if not palavras:
        return None
    for linha in linhas:
        texto = _sem_acento(str(linha.get("t", ""))).replace("-", " ")
        if all(p in texto for p in palavras):
            return linha
    return None


def linhas_da_interface(xml: str) -> list[dict]:
    """Cada texto da tela vira um ponto no meio do botão, do arquivo ou do título."""
    linhas = []
    for rotulo, (x1, y1, x2, y2) in nos_da_tela(xml):
        if x2 - x1 < 8 or y2 - y1 < 8:
            continue
        linhas.append({"t": rotulo.strip(), "x": (x1 + x2) // 2, "y": (y1 + y2) // 2})
    return linhas


_MOLDURA = (
    "voltar", "avancar", "recarregar", "favorit", "shield", "pagina inicial",
    "conexao e segura", "recompensa", "nova guia", "barra de endereco",
)


def _so_moldura(linhas: list[dict]) -> bool:
    itens = _titulos_visiveis(linhas)
    if not itens:
        return True
    return all(any(marca in _sem_acento(item) for marca in _MOLDURA) for item in itens)


def _videos_na_tela(linhas: list[dict]) -> list[str]:
    """Títulos de vídeo, sem o menu do YouTube nem o nome do canal."""
    fora = (
        "acessar o canal", "mais acoes", "pesquisar", "inscrever", "inicio",
        "shorts", "explorar", "voce", "tudo", "biblioteca", "inscritos",
    )
    videos = []
    for texto in _titulos_visiveis(linhas):
        chave = _sem_acento(texto)
        if len(texto) < 18 or any(p in chave for p in fora):
            continue
        if re.search(r"\bha \d+", chave):
            continue
        videos.append(texto)
    return videos


def _titulos_visiveis(linhas: list[dict]) -> list[str]:
    fora = (
        "visualizac", "inscric", "youtube.com", "m.youtube", "content-desc",
        *_MOLDURA,
    )
    vistos: list[str] = []
    for linha in linhas:
        texto = re.sub(r"\s+", " ", str(linha.get("t", ""))).strip()
        chave = _sem_acento(texto)
        if len(texto) < 3 or any(p in chave for p in fora):
            continue
        if texto not in vistos:
            vistos.append(texto)
    return vistos


def _tocar_rotulo(caixa: "TvBox", xml: str, texto: str) -> bool:
    for rotulo, bounds in nos_da_tela(xml):
        if texto.lower() in rotulo.lower():
            x1, y1, x2, y2 = bounds
            caixa._toque((x1 + x2) // 2, (y1 + y2) // 2)
            return True
    return False


def nos_da_tela(xml: str) -> list[tuple[str, tuple[int, int, int, int]]]:
    achados: list[tuple[str, tuple[int, int, int, int]]] = []
    for bruto in re.findall(r"<node\b([^>]*)/?>", xml):
        caixa = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', bruto)
        if not caixa:
            continue
        bounds = tuple(int(n) for n in caixa.groups())
        for atributo in ("text", "content-desc"):
            rotulo = re.search(rf'\b{atributo}="([^"]+)"', bruto)
            if rotulo and rotulo.group(1).strip():
                achados.append((rotulo.group(1), bounds))  # type: ignore[arg-type]
    return achados


def _guias(xml: str) -> int | None:
    achado = re.search(r"Ver (\d+) guias?", xml)
    return int(achado.group(1)) if achado else None


def _kb(texto: str, chave: str) -> int:
    achado = re.search(rf"{chave}:\s+(\d+)", texto)
    return int(achado.group(1)) if achado else 0


def _gb(kb: int) -> str:
    gb = kb / 1024 / 1024
    if abs(gb - round(gb)) < 0.15:
        return f"{round(gb)} GB"
    return f"{gb:.1f} GB".replace(".", ",")


_mantendo = False


def manter_conexao() -> None:
    """Deixa o ADB na TV box enquanto a Viviane estiver aberta."""
    global _mantendo
    if _mantendo:
        return
    _mantendo = True

    def ciclo() -> None:
        caixa = TvBox()
        while True:
            try:
                caixa.conectar()
                if not caixa._ligada():
                    caixa.resolver_host(forcar=True)
            except Exception as exc:
                log.debug("conexao tv: %s", exc)
            time.sleep(20)

    threading.Thread(target=ciclo, daemon=True, name="tvbox-conexao").start()
