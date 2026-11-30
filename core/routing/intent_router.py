from __future__ import annotations

import importlib.util
import json
import logging
import random
import re as _re
from datetime import datetime
from pathlib import Path

import yaml

log = logging.getLogger("Viviane")

_RULES_PATH = Path(__file__).parent.parent / "rules.yaml"

_ACCENT_MAP = str.maketrans({
    "á": "a", "à": "a", "â": "a", "ã": "a", "ä": "a",
    "é": "e", "è": "e", "ê": "e", "ë": "e",
    "í": "i", "ì": "i", "î": "i", "ï": "i",
    "ó": "o", "ò": "o", "ô": "o", "õ": "o", "ö": "o",
    "ú": "u", "ù": "u", "û": "u", "ü": "u",
    "ç": "c", "ñ": "n",
    "Á": "a", "À": "a", "Â": "a", "Ã": "a", "Ä": "a",
    "É": "e", "È": "e", "Ê": "e", "Ë": "e",
    "Í": "i", "Ì": "i", "Î": "i", "Ï": "i",
    "Ó": "o", "Ò": "o", "Ô": "o", "Õ": "o", "Ö": "o",
    "Ú": "u", "Ù": "u", "Û": "u", "Ü": "u",
    "Ç": "c", "Ñ": "n",
})


def _normalize(texto: str) -> str:
    return texto.translate(_ACCENT_MAP)

_CARREGADO: list[dict] | None = None


def _carregar_regras() -> list[dict]:
    global _CARREGADO
    if _CARREGADO is not None:
        return _CARREGADO
    try:
        with open(_RULES_PATH, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        _CARREGADO = data.get("intents", [])
    except Exception as e:
        log.warning(f"Erro ao carregar rules.yaml: {e}")
        _CARREGADO = []
    return _CARREGADO


def _match_keyword(c: str, rule: dict) -> dict | None:
    words = [_normalize(w) if isinstance(w, str) else w for w in rule["words"]]
    if not any(p in c for p in words):
        return None
    params = dict(rule.get("params", {}))
    extra = rule.get("extract", {})
    for nome, cfg in extra.items():
        marker = cfg.get("marker", "")
        pos = cfg.get("pos", "after")
        if isinstance(marker, str):
            marker = f" {marker} " if marker else ""
        if marker and marker in c:
            if pos == "before":
                # Take the part before the marker
                valor = c.split(marker)[0].strip()
                # Take the last word/number before the marker
                partes = valor.split()
                valor = partes[-1] if partes else ""
            else:
                # Default: take the part after the marker
                valor = c.split(marker)[-1].strip()
            if cfg.get("transform") == "title":
                valor = valor.title()
            params[nome] = valor
        else:
            # Try to find marker without strict space boundaries
            raw_marker = cfg.get("marker", "")
            if raw_marker and raw_marker in c:
                if pos == "before":
                    valor = c.split(raw_marker)[0].strip()
                    partes = valor.split()
                    valor = partes[-1] if partes else ""
                else:
                    valor = c.split(raw_marker)[-1].strip()
                if cfg.get("transform") == "title":
                    valor = valor.title()
                params[nome] = valor
            else:
                params[nome] = cfg.get("default", "")
    mapa = rule.get("map")
    if mapa:
        for k, v in mapa.items():
            if k in c:
                params[rule.get("param", "programa")] = v
                break
    return {"intent": rule["name"], "parametros": params}


def _match_prefix(c: str, rule: dict) -> dict | None:
    param = rule["param"]
    stopwords = [_normalize(w) for w in rule.get("stopwords", [])]
    excluir = [_normalize(w) for w in rule.get("exclude", [])]

    for prefixo in [_normalize(p) for p in rule["prefixes"]]:
        prefixo_lower = prefixo.lower()
        if not c.startswith(prefixo_lower):
            continue
        resto = c[len(prefixo_lower):].strip()
        if stopwords:
            padrao = r"^(?:" + "|".join(stopwords) + r")\s+"
            resto = _re.sub(padrao, "", resto).strip()
        if resto and resto not in excluir:
            return {"intent": rule["name"], "parametros": {param: resto}}
    return None


def _match_hora(c: str) -> dict | None:
    if any(p in c for p in ("horas", "hora", "que horas", "horario")):
        hora = datetime.now().strftime("%H:%M")
        return {"intent": "conversa", "parametros": {}, "resposta": f"São {hora}"}
    return None


def _match_data(c: str) -> dict | None:
    if any(p in c for p in ("data", "que dia", "dia e hoje", "dia de hoje")):
        data = datetime.now().strftime("%d de %B de %Y")
        return {"intent": "conversa", "parametros": {}, "resposta": f"Hoje é {data}"}
    return None


def _match_cumprimento(c: str) -> dict | None:
    palavras = set(c.split())
    if not (any(p in c for p in ("boa noite", "boa tarde", "bom dia", "e ai", "e aí")) or
            any(p in palavras for p in ("ola", "oi", "hey", "fala"))):
        return None
    fixas = {"boa noite": "Boa noite", "boa tarde": "Boa tarde", "bom dia": "Bom dia"}
    for k, v in fixas.items():
        if k in c:
            return {"intent": "conversa", "parametros": {}, "resposta": v}
    return {"intent": "conversa", "parametros": {}, "resposta": random.choice(["Oi", "Fala", "E aí"])}


def _match_shutdown_timer(c: str) -> dict | None:
    verbo = _re.search(r"\bdeslig(?:a|ue|ar)\b", c)
    if not verbo or _re.search(r"\b(?:tv|tvbox|caixa)\b", c):
        return None
    if any(p in c for p in (" em ", " daqui ")):
        nums = _re.findall(r"(\d+)", c)
        if nums:
            return {"intent": "comando_sistema", "parametros": {"acao": f"desligar em {nums[0]} minutos"}}
    # "desliga o PC", "desligue o computador": só desliga a máquina se ela for citada
    # (senão "desliga a luz" desligaria o PC).
    if _re.search(r"\b(pc|computador|maquina|notebook)\b", c):
        return {"intent": "comando_sistema", "parametros": {"acao": "desligar pc"}}
    return None


def _match_sistema_controle(c: str) -> dict | None:
    # Ordem import: checar primeiro os específicos
    acoes = [
        (["desligar o monitor", "desligar monitor", "apagar o monitor", "apagar monitor", "apagar a tela"], "desligar monitor"),
        (["sair da tela cheia", "sair de tela cheia"], "sair tela cheia"),
        (["tela cheia", "fullscreen", "modo tela cheia", "colocar em tela cheia"], "tela cheia"),
        (["minimizar a janela", "minimizar janela", "minimiza a janela", "minimiza essa janela"], "minimizar janela"),
        (["restaurar a janela", "restaurar janela", "restaura a janela", "restaurar a tela"], "restaurar janela"),
        (["esvaziar a lixeira", "esvaziar lixeira", "esvazia a lixeira", "limpar a lixeira", "limpar lixeira"], "esvaziar lixeira"),
        (["encaixar a esquerda", "encaixar na esquerda", "janela a esquerda", "janela à esquerda"], "encaixar esquerda"),
        (["encaixar a direita", "encaixar na direita", "janela a direita", "janela à direita"], "encaixar direita"),
        (["visao de tarefas", "visão de tarefas", "task view"], "visao de tarefas"),
        (["ferramenta de recorte", "recorte da tela", "captura de recorte"], "recorte"),
        (["recortar", "recorta isso"], "recortar"),
        (["copiar", "copia isso", "copie"], "copiar"),
        (["colar", "cola isso", "cole aqui"], "colar"),
        (["desfazer", "desfaz"], "desfazer"),
        (["refazer", "refaz"], "refazer"),
        (["selecionar tudo", "seleciona tudo"], "selecionar tudo"),
        (["salvar o arquivo", "salva o arquivo", "salvar arquivo", "salve o arquivo"], "salvar"),
        (["imprimir", "imprime"], "imprimir"),
        (["nova aba", "abrir nova aba"], "nova aba"),
        (["atualizar a pagina", "recarregar a pagina", "recarregar a página"], "atualizar pagina"),
        (["aumentar o zoom", "aproxima o zoom"], "aumentar zoom"),
        (["diminuir o zoom", "afasta o zoom"], "diminuir zoom"),
        (["ativar o som", "desmutar", "tirar do mudo", "ativa o som"], "ativar som"),
        (["desligar pc", "desligar computador", "desligar o pc"], "desligar pc"),
        (["bloquear pc", "bloquear computador", "trancar pc", "bloquear tela"], "bloquear"),
        (["reiniciar"], "reiniciar"),
        (["aumentar volume", "aumentar som", "volume mais alto", "aumenta o volume", "aumenta volume", "aumentar o volume", "aumentar o som", "subir volume", "subir o volume", "aumenta"], "aumentar volume"),
        (["diminuir volume", "diminuir som", "volume mais baixo", "abaixar", "diminui o volume", "diminui volume", "volume mais baixo", "tirar volume", "diminuir o volume", "diminui o som", "abaixar volume", "abaixar o volume", "diminuir"], "diminuir volume"),
        (["mutar", "silenciar", "sem som", "mudo", "muta", "mute"], "mutar"),
        (["print", "capturar tela", "tirar print", "screenshot", "foto da tela", "tira print"], "print"),
        (["minimizar tudo", "mostrar area de trabalho", "mostrar área de trabalho", "limpar tela", "minimiza tudo"], "minimizar tudo"),
        (["maximizar a tela", "maximizar tela", "maximize a tela", "maximize tela", "maximiza a tela", "maximizar a janela", "maximizar janela"], "maximizar janela"),
        (["fechar janela", "fechar programa", "fechar"], "fechar janela"),
        (["pausar", "pausa", "parar musica", "play pause", "para a musica"], "pausar"),
        (["proxima musica", "proxima faixa", "pular musica", "avançar", "avancar", "próxima", "proxima"], "proxima"),
        (["anterior", "voltar", "voltar faixa", "faixa anterior", "musica anterior"], "anterior"),
        (["sair da conta", "encerrar sessao", "logoff", "logout", "sair do windows", "sair do pc", "deslogar"], "sair"),
        (["hibernar", "hibernar pc", "hibernar computador"], "hibernar"),
        (["suspender", "dormir", "dormir pc"], "suspender"),
        (["desligar agora", "desliga agora", "desligar ja"], "desligar agora"),
        (["cancelar desligamento", "cancelar shutdown"], "cancelar desligamento"),
        (["listar processos", "listar programmes", "listar aplicativos", "listar apps", "listar windows"], "listar processos"),
    ]

    # "reiniciar" precisa de contexto extra
    if "reiniciar" in c and any(p in c for p in ("pc", "computador", "maquina")):
        return {"intent": "comando_sistema", "parametros": {"acao": "reiniciar"}}

    for palavras, acao in acoes:
        if any(p in c for p in palavras):
            return {"intent": "comando_sistema", "parametros": {"acao": acao}}
    return None


def _match_conhecimento_listar(c: str) -> dict | None:
    if any(p in c for p in ("o que voce conhece", "liste os temas", "mostre o que sabe",
                             "liste conhecimento", "categorias",
                             "o que voce tem", "quais temas", "mostre temas")):
        return {"intent": "listar_conhecimento", "parametros": {}}
    return None


def _match_verificar_programa(c: str) -> dict | None:
    padroes = [
        r"(esta|tá|está)\s+(\w+)\s+(aberto|rodando|executando|ativo)",
        r"(\w+)\s+(esta|tá|está)\s+(aberto|rodando|executando|ativo)",
        r"verificar\s+(estado|status)\s+(de|do|da)\s+(\w+)",
        r"checar\s+(se\s+)?(\w+)\s+(esta|tá|está)",
    ]
    for padrao in padroes:
        m = _re.search(padrao, c)
        if m:
            grupos = [g for g in m.groups() if g and g not in ("esta", "tá", "está", "aberto", "rodando", "executando", "ativo", "de", "do", "da", "se", "verificar", "estado", "status")]
            if grupos:
                return {"intent": "verificar_programa", "parametros": {"programa": grupos[-1]}}
    return None


def _match_abrir_pasta(c: str) -> dict | None:
    """Detecta 'abrir pasta X', 'abre pasta', 'abrir diretorio', 'abrir explorer'."""
    padroes = [
        r"abr[ei][rd]?\s+(?:a\s+)?(?:pasta|diretorio|diretory|explorer|explorador|explorar)\s+(.+)",
        r"abr[ei][rd]?\s+(?:o|a)\s+(?:caminho|pasta|diretorio)\s+(.+)",
        r"abr[ei][rd]?\s+(?:a\s+)?pasta\s+(.+)",
        r"abre\s+(?:o|a)\s+(?:caminho|pasta|diretorio)\s+(.+)",
    ]
    for padrao in padroes:
        m = _re.search(padrao, c)
        if m:
            caminho = m.group(1).strip().strip('"').strip("'")
            if caminho:
                return {"intent": "abrir_pasta", "parametros": {"caminho": caminho}}
    return None


def _match_sistema(c: str) -> dict | None:
    """Detecta 'sistema' / 'diagnostico'."""
    if any(p in c for p in ("sistema", "diagnostico", "status do sistema", "como esta o sistema",
                              "saude do pc", "informacoes do sistema", "informações do sistema",
                              "status pc", "como esta o pc", "status sistema")):
        return {"intent": "sistema", "parametros": {}}
    return None


def _match_ip_local(c: str) -> dict | None:
    """Detecta perguntas sobre IP local / nome do PC."""
    if any(p in c for p in ("meu ip", "ip local", "ip da maquina", "ip da m\u00e1quina",
                              "qual meu ip", "qual o ip", "meu ip local",
                              "nome do pc", "nome do computador", "nome da maquina",
                              "hostname", "host name", "endeco de rede", "endere\u00e7o de rede",
                              "ip de rede", "qual o nome do pc")):
        return {"intent": "ip_local", "parametros": {}}
    return None


def _match_ip_publico(c: str) -> dict | None:
    if any(p in c for p in ("ip publico", "ip público", "ip externo", "ip da internet",
                              "qual meu ip de fora", "meu ip externo", "ip publico")):
        return {"intent": "ip_publico", "parametros": {}}
    return None


def _match_executar_cmd(c: str) -> dict | None:
    """Detecta 'executa X', 'roda X', 'cmd X' como comando PowerShell."""
    padroes = [
        r"executa\s+(.+)",
        r"executar\s+(.+)",
        r"roda\s+(.+)",
        r"rodar\s+(.+)",
        r"cmd\s+(.+)",
        r"comando\s+(.+)",
        r"powershell\s+(.+)",
    ]
    for padrao in padroes:
        m = _re.search(padrao, c)
        if m:
            cmd = m.group(1).strip()
            if cmd and cmd not in ("o", "a", "de", "do", "da", "programa", "programas", "janela"):
                return {"intent": "executar_cmd", "parametros": {"comando": cmd}}
    return None


def _match_traduzir(c: str) -> dict | None:
    """Detecta 'traduzir X para Y' / 'traduz X em Y'."""
    padroes = [
        r"traduz[ia]r?\s+(.+?)\s+(?:para|em|to)\s+(\w+)",
        r"traduz[ia]r?\s+(.+)",
    ]
    for padrao in padroes:
        m = _re.search(padrao, c)
        if m:
            texto = m.group(1).strip()
            idioma = m.group(2).strip() if m.lastindex and m.lastindex >= 2 else ""
            return {"intent": "traduzir", "parametros": {"texto": texto, "idioma": idioma}}
    return None


def _match_controle_servico(c: str) -> dict | None:
    """Detecta 'iniciar/parar/reiniciar/pausar servico X'."""
    padroes = [
        r"(iniciar|parar|reiniciar|pausar|start|stop)\s+servi[çc]o\s+(.+)",
        r"(iniciar|parar|reiniciar|pausar)\s+o\s+servi[çc]o\s+(.+)",
    ]
    for padrao in padroes:
        m = _re.search(padrao, c)
        if m:
            acao = m.group(1).strip()
            nome = m.group(2).strip()
            return {"intent": "controle_servico", "parametros": {"acao": acao, "nome": nome}}
    return None


def _match_configuracao(c: str) -> dict | None:
    """Detecta 'configuracao de X', 'abrir configuracao de X', 'configuracao'."""
    padroes = [
        r"configura[çc][aã]o\s+(?:de\s+)?(.+)",
        r"abrir\s+configura[çc][aã]o\s+(?:de\s+)?(.+)",
        r"configura\s+(?:de\s+)?(.+)",
        r"^configuracao$",
        r"^abrir configuracao$",
        r"^mostrar configuracao$",
        r"^exibir configuracao$",
    ]
    for padrao in padroes:
        m = _re.search(padrao, c)
        if m:
            pagina = m.group(1).strip() if m.groups() else ""
            if pagina:
                return {"intent": "configuracao", "parametros": {"pagina": pagina}}
            return {"intent": "configuracao", "parametros": {"pagina": ""}}
    return None


_HANDLERS_COMPLEXOS = [
    _match_shutdown_timer,
    _match_hora,
    _match_data,
    _match_sistema_controle,
    _match_sistema,
    _match_cumprimento,
    _match_conhecimento_listar,
    _match_verificar_programa,
    _match_abrir_pasta,
    _match_ip_publico,
    _match_ip_local,
    _match_controle_servico,
    _match_configuracao,
    _match_traduzir,
]


# Handlers que devem rodar ANTES das regras YAML de prefixo genérico
# (evitam que "executar X" seja classificado como abrir_programa)
def _match_ativar_som(c: str) -> dict | None:
    """'ativar o som' não pode cair no prefixo 'ativar ' (que troca de janela)."""
    if any(p in c for p in ("ativar o som", "ativar som", "desmutar", "tirar do mudo", "ativa o som")):
        return {"intent": "comando_sistema", "parametros": {"acao": "ativar som"}}
    return None


def _match_nova_aba(c: str) -> dict | None:
    """'abrir nova aba' não pode cair no prefixo genérico 'abrir'."""
    if "nova aba" in c:
        return {"intent": "comando_sistema", "parametros": {"acao": "nova aba"}}
    return None


def _match_tvbox(c: str) -> dict | None:
    from core.skills.tvbox import interpretar_tvbox

    return interpretar_tvbox(c)


def _match_rede_pc(c: str) -> dict | None:
    from core.skills.rede_pc import interpretar_rede

    return interpretar_rede(c)


def _match_tela_pc(c: str) -> dict | None:
    """A tela deste PC. A da TV continua no comando da caixa."""
    if any(marca in c for marca in ("tv box", "tvbox", " na tv", " da tv", " a tv", "caixa", "rpc")):
        return None
    frases = (
        "o que esta na tela", "o que esta na minha tela", "o que tem na tela",
        "o que tem na minha tela", "o que aparece na tela",
        "o que ta na tela", "analisa a tela", "analise a tela", "analisar a tela",
        "olha a tela", "olhe a tela", "veja a tela", "le a tela", "ler a tela",
        "o que esta aberto", "o que esta sendo executado", "o que esta rodando",
        "o que ta sendo executado", "o que ta aberto",
    )
    if any(frase in c for frase in frases):
        return {"intent": "analisar_ecra", "parametros": {"pergunta": c}}
    return None


_HANDLERS_PRE_YAML = [
    _match_tvbox,
    _match_rede_pc,
    _match_tela_pc,
    _match_ativar_som,
    _match_nova_aba,
    _match_executar_cmd,
    _match_abrir_pasta,
    _match_controle_servico,
    _match_configuracao,
]


_ORDEM = _re.compile(
    r"\b(?:abr\w+|fech\w+|lig\w+|deslig\w+|paus\w+|pare|parar|"
    r"aument\w+|dimin\w+|coloc\w+|toca|toque|tocar|execut\w+|reinic\w+|"
    r"mut\w+|volume|mudo)\b"
)
_PERGUNTA = _re.compile(
    r"\b(?:o que|qual|quais|como|por que|porque|quem|quando|onde|"
    r"me fala|me conta|me explica|me diz)\b|\?"
)


def comando_sem_regra(comando: str) -> bool:
    """Frase que não é pergunta. Se nenhuma regra pegou, vai para o Cursor."""
    c = _normalize((comando or "").lower())
    if _PERGUNTA.search(c):
        return False
    return True


def e_pedido_de_acao(comando: str) -> bool:
    """Ordem para fazer algo. Pergunta continua sendo conversa."""
    c = _normalize((comando or "").lower())
    if _PERGUNTA.search(c):
        return False
    return _ORDEM.search(c) is not None


def detectar(comando: str, aprendidos: dict[str, dict] | None = None) -> dict | None:
    """Tenta detectar intencao do comando. Retorna dict ou None se nada encaixar."""
    c = _normalize(comando.lower().strip())

    # Regra real primeiro. Frase decorada não pode tapar TV, PC ou rede.
    for handler in _HANDLERS_PRE_YAML:
        resultado = handler(c)
        if resultado:
            return resultado

    # 3. Regras YAML
    for rule in _carregar_regras():
        tipo = rule.get("type", "keyword")
        if tipo == "keyword":
            resultado = _match_keyword(c, rule)
        elif tipo == "extract":
            resultado = _match_keyword(c, rule)
        elif tipo == "prefix":
            resultado = _match_prefix(c, rule)
        else:
            continue
        if resultado:
            return resultado

    # 4. Handlers complexos (Python)
    for handler in _HANDLERS_COMPLEXOS:
        resultado = handler(c)
        if resultado:
            return resultado

    if aprendidos and c in aprendidos:
        item = dict(aprendidos[c])
        if item.get("intent") not in (None, "", "conversa"):
            return item

    return None


def recarregar() -> None:
    global _CARREGADO
    _CARREGADO = None
    _carregar_regras()
