"""Liga os blocos na ordem em que uma pessoa pensaria."""

from __future__ import annotations

import re

from core.blocos.acoes import executar as executar_acao
from core.blocos.aprendizagem import Aprendizagem, aprendiz
from core.blocos.banco import Banco, infos
from core.blocos.busca import responder as buscar
from core.blocos.humano import ler_frase, resposta_de_quem_ouve, resto_da_correcao
from core.blocos.inteligencia import decidir
from core.conversa import registrar

_BUSCA = {"buscar_web", "fetch_page", "noticias", "previsao_tempo"}
_RUIM = ("erro:", "não reconheci", "nao reconheci", "não consegui", "nao consegui", "nada foi executado")


def atender(
    assistente,
    comando: str,
    *,
    falar_resposta: bool = True,
    memoria: Aprendizagem | None = None,
    banco: Banco | None = None,
) -> str:
    memoria = memoria or aprendiz()
    base = banco if banco is not None else infos()

    fechado = _continuar_aparelho(assistente, comando, falar_resposta, memoria, base)
    if fechado is not None:
        return fechado

    escolha = _escolher_canal_da_lista(assistente, comando)
    if escolha is not None:
        return escolha

    leitura = ler_frase(comando)
    substituir = False

    if leitura.ato == "correcao":
        resto = resto_da_correcao(comando)
        if _correcao_aproveitavel(resto):
            trocado = _trocar_aparelho(assistente, resto, falar_resposta, memoria, base)
            if trocado is not None:
                return trocado
            if ler_frase(resto).ato == "narracao":
                texto = "Diz o comando de novo, no computador ou na TV box."
                registrar("assistente", texto)
                return texto
            substituir = True
            memoria.armar_substituicao()
            base.armar_substituicao()
            comando = resto
            leitura = ler_frase(resto)
        else:
            memoria.invalidar_ultimo()
            base.invalidar_ultimo()
            texto = resposta_de_quem_ouve(leitura)
            registrar("assistente", texto)
            return texto

    if leitura.ato == "narracao":
        memoria.cancelar_substituicao()
        base.cancelar_substituicao()
        texto = resposta_de_quem_ouve(leitura)
        memoria.gravar(comando, leitura.ato, leitura.objetivo, "humano", "conversa", texto)
        registrar("assistente", texto)
        return texto

    from core.blocos.varios import partir_comandos

    partes = partir_comandos(comando)
    if len(partes) > 1:
        respostas = [
            atender(
                assistente,
                parte,
                falar_resposta=falar_resposta,
                memoria=memoria,
                banco=base,
            )
            for parte in partes
        ]
        return " ".join(trecho.strip() for trecho in respostas if trecho and trecho.strip())

    def confirmar() -> None:
        assistente._falar_se_ativo("Deixa eu confirmar esse comando.", falar_resposta=falar_resposta)

    intencao = decidir(
        assistente.cerebro,
        comando,
        leitura,
        memoria,
        confirmar,
        banco=base,
        assistente=assistente,
        usar_banco=not substituir,
    )
    intent = str(intencao.get("intent") or "conversa")
    bloco = str(intencao.get("bloco") or "humano")
    params = intencao.get("parametros") or {}

    if intent == "perguntar_aparelho":
        resposta = str(intencao.get("resposta") or "No computador ou na TV box?")
        registrar("assistente", resposta)
        return resposta

    if intent == "tvbox" and str(params.get("acao")) not in ("status", ""):
        assistente._destino_fixo = "tv"

    from core.blocos.mesa import resposta_pronta

    pronto = resposta_pronta(comando)
    if pronto:
        _lembrar(
            base, memoria, comando, leitura, "busca", "tvbox",
            {"acao": "casa"}, pronto, substituir, {"origem": "casa"},
            assistente=assistente,
        )
        registrar("assistente", pronto)
        return pronto

    ctx = assistente._contexto(comando, params, falar_resposta=falar_resposta)
    if intencao.get("origem") == "banco" and intencao.get("resposta"):
        resposta = str(intencao["resposta"])
    elif params.get("destino") in ("tv", "pc", "ambos"):
        resposta = _reexecutar_aparelho(assistente, comando, params, falar_resposta)
    elif bloco == "busca" or intent in _BUSCA:
        resposta = executar_acao(intent, ctx) or ""
        if not resposta:
            resposta = buscar(comando, assistente.conhecimento, assistente.cerebro, ctx.falar, ctx)
    elif bloco == "acoes":
        resposta = executar_acao(intent, ctx) or ""
    else:
        resposta = str(intencao.get("resposta") or "")
        if not resposta and leitura.ato == "pergunta":
            resposta = buscar(comando, assistente.conhecimento, assistente.cerebro, ctx.falar, ctx)
        if not resposta:
            from core.blocos.mesa import contexto

            casa = contexto()
            dica = (
                f"{comando}\n\n"
                + (f"Casa: {casa}\n\n" if casa else "")
                + "Pense como a pessoa: diga o que ela quer no fim, em uma ou duas frases. "
                "Não invente que apertou botão."
            )
            resposta = assistente.cerebro.processar(dica)
        resposta = _guardar_conhecimento(assistente, resposta)

    _lembrar(
        base, memoria, comando, leitura, bloco, intent, params, resposta, substituir, intencao,
        assistente=assistente,
    )
    if resposta:
        registrar("assistente", resposta)
    return resposta or ""


def _escolher_canal_da_lista(assistente, comando: str) -> str | None:
    from core.skills.catalogo_tv import escolher_canal, nome_falado
    from core.skills.tvbox import TvBox

    baixo = " ".join((comando or "").lower().split())
    if baixo.startswith("não") or baixo.startswith("nao"):
        return None
    escolhido = escolher_canal(comando)
    if escolhido is None:
        return None
    if not escolhido:
        return "Diga o número da lista ou o nome do canal."
    assistente._destino_fixo = "tv"
    texto = TvBox().ir_canal(escolhido)
    registrar("assistente", texto)
    return texto or f"Troquei para o canal {nome_falado(escolhido)}."


def _correcao_aproveitavel(resto: str) -> bool:
    if not resto:
        return False
    from core.banco_comandos import banco as comandos

    if comandos().escolha(resto):
        return True
    return ler_frase(resto).ato in ("pedido", "pergunta")


def _continuar_aparelho(assistente, comando: str, falar_resposta: bool, memoria: Aprendizagem, base: Banco) -> str | None:
    plano = getattr(assistente, "_espera_aparelho", None)
    if plano is None:
        return None
    from core.banco_comandos import banco as comandos

    destino = comandos().escolha(comando)
    if not destino:
        assistente._espera_aparelho = None
        return None
    assistente._espera_aparelho = None
    if destino == "tv":
        assistente._destino_fixo = "tv"
    elif destino == "pc":
        assistente._destino_fixo = "pc"
    resposta = assistente._executar_no_aparelho(destino, plano, comando, falar_resposta=falar_resposta) or ""
    frase = getattr(plano, "comando", "") or comando
    params = {
        "destino": destino,
        "tv_acao": plano.tv_acao,
        "pc_acao": plano.pc_acao,
        "vezes": plano.vezes,
        "comando": frase,
    }
    intent = "tvbox" if destino == "tv" else "comando_sistema" if destino == "pc" else "aparelho"
    if resposta and not _ruim(resposta):
        base.guardar(frase, "acao", "acoes", intent, params, resposta)
        memoria.gravar(frase, "pedido", "aparelho", "acoes", intent, resposta, params)
    if resposta:
        registrar("assistente", resposta)
    return resposta or "Pronto."


def _trocar_aparelho(assistente, resto: str, falar_resposta: bool, memoria: Aprendizagem, base: Banco) -> str | None:
    from core.banco_comandos import Plano, banco as comandos

    destino = comandos().escolha(resto)
    if not destino:
        return None
    ultimo = base.ultimo()
    params = (ultimo or {}).get("parametros") or {}
    if not params.get("destino"):
        return None
    frase = str(params.get("comando") or ultimo["frase"])
    plano = Plano(
        "memoria",
        str(params.get("tv_acao") or "play"),
        str(params.get("pc_acao") or "pausar"),
        int(params.get("vezes") or 1),
        frase,
    )
    resposta = assistente._executar_no_aparelho(destino, plano, frase, falar_resposta=falar_resposta) or ""
    novos = dict(params)
    novos["destino"] = destino
    if resposta and not _ruim(resposta):
        base.guardar(frase, "acao", "acoes", str(ultimo["intent"]), novos, resposta, substituir=True)
        memoria.gravar(frase, "pedido", "aparelho", "acoes", str(ultimo["intent"]), resposta, novos, substituir=True)
    if resposta:
        registrar("assistente", resposta)
    return resposta or "Pronto."


def _reexecutar_aparelho(assistente, comando: str, params: dict, falar_resposta: bool) -> str:
    from core.banco_comandos import Plano

    frase = str(params.get("comando") or comando)
    plano = Plano(
        "memoria",
        str(params.get("tv_acao") or "play"),
        str(params.get("pc_acao") or "pausar"),
        int(params.get("vezes") or 1),
        frase,
    )
    return assistente._executar_no_aparelho(
        str(params.get("destino")), plano, frase, falar_resposta=falar_resposta
    ) or ""


def _dominio(intent: str, bloco: str) -> str:
    if intent == "tvbox":
        return "TV"
    if intent in ("comando_sistema", "abrir_programa", "abrir_pasta", "executar_cmd"):
        return "Computador"
    if intent in _BUSCA or bloco == "busca":
        return "Fato"
    return "Geral"


def _vale_licao(resposta: str) -> bool:
    texto = (resposta or "").strip()
    if len(texto) < 20 or _ruim(texto):
        return False
    baixo = texto.lower()
    return not baixo.startswith((
        "tô aqui", "to aqui", "apertei ", "rolei ", "ainda não anotei", "ainda nao anotei",
    ))


def _ensinar(assistente, frase: str, resposta: str, dominio: str) -> None:
    """Guarda a lição na base que a busca consulta, seja TV, PC ou conversa."""
    if assistente is None or not _vale_licao(resposta):
        return
    base = getattr(assistente, "conhecimento", None)
    if base is None:
        return
    try:
        base.adicionar(frase[:80], resposta[:800], dominio, fonte="viviane")
    except Exception:
        return


def _lembrar(
    base, memoria, comando, leitura, bloco, intent, params, resposta, substituir, intencao,
    assistente=None,
) -> None:
    if str(params.get("acao")) in ("status", "conectado") and not _pediu_status(comando):
        memoria.gravar(comando, leitura.ato, leitura.objetivo, bloco, "nao_entendi", resposta or "", params)
        return
    if not resposta or _ruim(resposta) or intent in ("nao_entendi", "perguntar_aparelho"):
        if substituir:
            base.cancelar_substituicao()
            memoria.cancelar_substituicao()
        else:
            memoria.gravar(comando, leitura.ato, leitura.objetivo, bloco, intent, resposta or "", params)
        return
    frase = str(intencao.get("frase_banco") or comando)
    tipo = "busca" if bloco in ("busca", "banco", "humano") or intent in _BUSCA or intent == "conversa" else "acao"
    dominio = _dominio(intent, bloco)
    if intent == "conversa" and leitura.ato != "pergunta" and not _vale_licao(resposta):
        memoria.gravar(comando, leitura.ato, leitura.objetivo, bloco, intent, resposta, params, substituir=substituir)
        return
    base.guardar(frase, tipo, bloco if bloco != "banco" else "busca", intent, params, resposta, substituir=substituir)
    memoria.gravar(frase, leitura.ato, leitura.objetivo, bloco, intent, resposta, params, substituir=substituir)
    _ensinar(assistente, frase, resposta, dominio)


def _pediu_status(comando: str) -> bool:
    c = (comando or "").lower()
    return any(p in c for p in ("status", "está ligada", "esta ligada", "tá ligada", "ta ligada", "como está", "como esta"))


def _ruim(resposta: str) -> bool:
    baixo = (resposta or "").lower()
    return any(baixo.startswith(trecho) for trecho in _RUIM)


def _guardar_conhecimento(assistente, resposta: str) -> str:
    if not resposta:
        return ""
    match = re.search(r"\[KNOWLEDGE:\s*(.*?)\|(.*?)\|(.*?)\]", resposta)
    if not match:
        return resposta
    assistente.conhecimento.adicionar(match.group(1).strip(), match.group(2).strip(), match.group(3).strip())
    return re.sub(r"\s*\[KNOWLEDGE:.*?\]", "", resposta).strip()
