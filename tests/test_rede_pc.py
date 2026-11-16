from core.routing.intent_router import detectar, e_pedido_de_acao
from core.skills.rede_pc import RedePc, interpretar_rede


def test_ligar_o_pc_da_rede_nao_e_a_tv_nem_desligar():
    assert interpretar_rede("ligar o pc")["intent"] == "rede_pc"
    assert interpretar_rede("ligar o asus")["intent"] == "rede_pc"
    assert interpretar_rede("ligar a tv") is None
    assert interpretar_rede("desligar o pc") is None
    assert detectar("ligar o computador da rede")["intent"] == "rede_pc"
    assert detectar("desliga o pc")["intent"] == "comando_sistema"
    assert detectar("ligar a tv")["parametros"]["acao"] == "acender"


def test_memoria_nao_tapa_comando_real():
    aprendido = {"pare o video do youtube": {"intent": "conversa", "parametros": {}}}

    assert detectar("pare o video do youtube", aprendido)["intent"] == "tvbox"


def test_ordem_solta_nao_vira_conversa():
    assert e_pedido_de_acao("aumenta o volume") is True
    assert e_pedido_de_acao("como eu ligo o pc?") is False


def test_ligar_manda_o_pacote_e_espera_resposta():
    enviados = []
    pings = iter([False, False, True])

    texto = RedePc(
        ping=lambda ip: next(pings),
        enviar=lambda mac: enviados.append(mac),
        esperar=lambda _seg: None,
    ).ligar()

    assert enviados == ["70-4D-7B-2C-0C-F2"]
    assert "Liguei" in texto
    assert "192.168.2.105" in texto
