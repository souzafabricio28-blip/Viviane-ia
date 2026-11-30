"""Inteligência: escolhe o bloco. O banco vem primeiro. O que ela não sabe, a ponte manda para o Cursor."""

from __future__ import annotations

from core.blocos.aprendizagem import Aprendizagem
from core.blocos.banco import Banco, pede_fresco
from core.blocos.humano import Leitura


_BUSCA = {"buscar_web", "fetch_page", "previsao_tempo", "noticias", "buscar_conhecimento", "listar_conhecimento"}


def bloco_da_intent(intent: str) -> str:
    if intent in _BUSCA:
        return "busca"
    if intent in ("conversa", "nao_entendi", ""):
        return "humano"
    return "acoes"


def decidir(
    cerebro,
    comando: str,
    leitura: Leitura,
    memoria: Aprendizagem,
    confirmar,
    *,
    banco: Banco | None = None,
    assistente=None,
    usar_banco: bool = True,
) -> dict:
    """Devolve intent e parametros. Narrar não chama a ponte."""
    from core.skills.catalogo_tv import entender_canal, entender_favorito
    from core.skills.jarvis import entender as entender_jarvis

    favorito = entender_favorito(comando)
    if favorito:
        return {"intent": "tvbox", "parametros": favorito, "bloco": "acoes"}
    canal = entender_canal(comando)
    if canal:
        return {"intent": "tvbox", "parametros": canal, "bloco": "acoes"}
    jarvis = entender_jarvis(comando)
    if jarvis:
        return jarvis
    from core.skills.tvbox import _pedido_agenda

    agenda = _pedido_agenda(comando)
    if agenda:
        return {"intent": "tvbox", "parametros": agenda["parametros"], "bloco": "acoes"}
    from core.skills.tvbox import _e_previsao

    if _e_previsao(comando):
        intencao = cerebro.detectar_intencao(comando)
        if str(intencao.get("intent") or "") == "previsao_tempo":
            intencao["bloco"] = "busca"
            intencao["parametros"] = intencao.get("parametros") or {}
            return intencao
    if leitura.ato == "narracao":
        return {"intent": "conversa", "parametros": {}, "bloco": "humano"}

    if usar_banco and banco is not None and not pede_fresco(comando):
        guardado = banco.achar(comando)
        if guardado and guardado.get("parametros", {}).get("acao") not in ("status", "conectado"):
            return _do_banco(guardado)

    if assistente is not None:
        pergunta = _perguntar_aparelho(assistente, comando)
        if pergunta is not None:
            return pergunta
        if getattr(assistente, "_destino_fixo", None) == "tv":
            na_tv = _como_tv(comando)
            if na_tv is not None:
                return na_tv

    intencao = cerebro.detectar_intencao(comando)
    intent = str(intencao.get("intent") or "conversa")
    if intent != "nao_entendi":
        intencao["bloco"] = bloco_da_intent(intent)
        intencao["parametros"] = intencao.get("parametros") or {}
        return intencao

    parecido = memoria.parecido(comando)
    if parecido and parecido.get("resultado") and parecido["intent"] == "conversa":
        return {
            "intent": "conversa",
            "parametros": {},
            "bloco": "banco",
            "resposta": parecido["resultado"],
            "origem": "banco",
        }
    if parecido and parecido["intent"] not in ("conversa", "nao_entendi"):
        return {
            "intent": parecido["intent"],
            "parametros": parecido.get("parametros") or {},
            "bloco": parecido["bloco"],
        }

    if leitura.ato == "pergunta":
        return {"intent": "conversa", "parametros": {}, "bloco": "humano"}

    confirmar()
    from core.ponte import pedir_analise

    vindo = pedir_analise(comando)
    if not vindo:
        return {"intent": "nao_entendi", "parametros": {}, "bloco": "humano"}
    intent = str(vindo.get("intent") or "conversa")
    bloco = bloco_da_intent(intent)
    params = vindo.get("parametros") or {}
    frase = _frase_aprendida(comando)
    if intent not in ("conversa", "nao_entendi", "perguntar_aparelho"):
        tipo = "busca" if bloco == "busca" else "acao"
        if banco is not None:
            banco.guardar(frase, tipo, bloco, intent, params, "")
        memoria.gravar(frase, leitura.ato, leitura.objetivo, bloco, intent, "", params)
    return {
        "intent": intent,
        "parametros": params,
        "bloco": bloco,
        "origem": "ponte",
        "frase_banco": frase,
    }


def _frase_aprendida(comando: str) -> str:
    """Tira o texto de exemplo da caixa para gravar o pedido de verdade."""
    texto = " ".join((comando or "").split())
    baixo = texto.lower()
    prefixo = "escreva uma mensagem"
    if baixo.startswith(prefixo):
        texto = texto[len(prefixo):].lstrip(" .:")
    return texto.strip() or (comando or "").strip()


def _do_banco(guardado: dict) -> dict:
    if guardado["tipo"] == "busca":
        return {
            "intent": "conversa",
            "parametros": {},
            "bloco": "banco",
            "resposta": guardado["conteudo"],
            "origem": "banco",
        }
    return {
        "intent": guardado["intent"],
        "parametros": guardado["parametros"],
        "bloco": guardado["bloco"] if guardado["bloco"] in ("acoes", "busca") else "acoes",
        "origem": "banco",
        "frase_banco": guardado["frase"],
    }


def _perguntar_aparelho(assistente, comando: str) -> dict | None:
    from core.banco_comandos import banco as comandos

    plano = comandos().decidir(comando)
    if plano is None:
        return None
    fixo = getattr(assistente, "_destino_fixo", None)
    if fixo in ("tv", "pc"):
        return {
            "intent": "aparelho",
            "parametros": {
                "destino": fixo,
                "tv_acao": plano.tv_acao,
                "pc_acao": plano.pc_acao,
                "vezes": plano.vezes,
                "comando": plano.comando or comando,
            },
            "bloco": "acoes",
            "frase_banco": plano.comando or comando,
        }
    assistente._espera_aparelho = plano
    return {
        "intent": "perguntar_aparelho",
        "parametros": {},
        "bloco": "humano",
        "resposta": "No computador ou na TV box?",
    }


def _como_tv(comando: str) -> dict | None:
    """No modo TV, o comando vale para a caixa mesmo sem a pessoa repetir 'na tv'."""
    from core.skills.tvbox import _e_previsao, _sem_acento, _tela_do_pc, fala_da_tv, interpretar_tvbox

    c = _sem_acento(comando)
    if _tela_do_pc(c) or "computador" in c or _e_previsao(c):
        return None
    frase = comando if fala_da_tv(c) else f"{comando} na tv"
    lido = interpretar_tvbox(frase)
    acao = str((lido or {}).get("parametros", {}).get("acao") or "")
    if acao in ("", "conectado", "status"):
        return None
    return {"intent": "tvbox", "parametros": lido["parametros"], "bloco": "acoes"}
