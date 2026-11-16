from core.routing.intent_router import detectar
from core.skills.tvbox import TvBox, interpretar_tvbox, nos_da_tela


def test_parar_o_youtube_aperta_pause_na_tv():
    assert interpretar_tvbox("pare o video do youtube")["parametros"]["acao"] == "play"
    assert interpretar_tvbox("para a youtube")["parametros"]["acao"] == "play"
    assert interpretar_tvbox("para todos os videos de youtube no apptv")["parametros"]["acao"] == "play"
    assert interpretar_tvbox("para a esquerda")["parametros"]["acao"] == "esquerda"
    assert detectar("pare o video do youtube")["intent"] == "tvbox"


def test_scroll_para_baixo_duas_vezes():
    assert interpretar_tvbox("scroll para baixo duas vezes")["parametros"] == {
        "acao": "pagina_abaixo",
        "vezes": 2,
    }
    assert interpretar_tvbox("rola o scroll para cima")["parametros"]["acao"] == "pagina_acima"
    assert detectar("abrir youtube")["parametros"]["acao"] == "youtube"
    assert detectar("busque no youtube todos os episodios dos chaves")["parametros"]["acao"] == "tocar"
    assert detectar("inicio do youtube")["parametros"]["acao"] == "inicio_youtube"
    assert detectar("deu play")["parametros"]["acao"] == "play"
    assert detectar("dar play no video")["parametros"]["acao"] == "play_visivel"
    assert detectar("dar play no video chapolin")["parametros"] == {
        "acao": "tocar", "valor": "chapolin", "tela_cheia": True,
    }
    assert detectar("de play no mw informatica")["parametros"] == {
        "acao": "tocar", "valor": "mw informatica", "tela_cheia": True,
    }
    assert "chapolin" in interpretar_tvbox("desplay no video chapolin colorado")["parametros"]["valor"]


def test_frases_da_tv_box():
    assert interpretar_tvbox("abrir o youtube na tv")["parametros"]["acao"] == "youtube"
    assert interpretar_tvbox("abrir o youtube no brave da tv")["parametros"]["acao"] == "youtube_brave"
    assert interpretar_tvbox("modo escuro na tv box")["parametros"]["acao"] == "escuro"
    assert interpretar_tvbox("apagar a tela da tv")["parametros"]["acao"] == "apagar"
    assert interpretar_tvbox("desligar a tv box")["parametros"]["acao"] == "desligar"
    assert interpretar_tvbox("ligar a tv")["parametros"]["acao"] == "acender"
    assert interpretar_tvbox("memória da tv box")["parametros"]["acao"] == "memoria"
    assert interpretar_tvbox("fixar o youtube na tv")["parametros"]["acao"] == "fixar_youtube"
    assert interpretar_tvbox("abrir o chrome") is None


def test_router_reconhece_a_tv_antes_de_abrir_programa():
    resultado = detectar("abrir o youtube na tv box")

    assert resultado == {"intent": "tvbox", "parametros": {"acao": "youtube"}}


def test_apagar_a_tela_nao_desliga_o_aparelho():
    enviados = []

    def falso(args):
        enviados.append(args)
        return 0, "device"

    TvBox(executar=falso).executar("apagar")
    juntos = " ".join(" ".join(item) for item in enviados)

    assert "avmute" in juntos
    assert "reboot" not in juntos


def test_memoria_le_o_total():
    def falso(args):
        if "meminfo" in " ".join(args):
            return 0, "MemTotal:        2097152 kB\nMemAvailable:     368224 kB\n"
        return 0, "device"

    texto = TvBox(executar=falso).executar("memoria")

    assert "2 GB" in texto
    assert "359" in texto or "360" in texto


def test_botoes_do_controle():
    assert interpretar_tvbox("ok na tv")["parametros"]["acao"] == "ok"
    assert interpretar_tvbox("mudo na tv box")["parametros"]["acao"] == "mudo"
    assert interpretar_tvbox("voltar rapido na tv")["parametros"]["acao"] == "retroceder"
    assert interpretar_tvbox("canal 15 na tv")["parametros"] == {"acao": "digitar", "valor": "15"}
    assert interpretar_tvbox("subir 3 vezes na tv")["parametros"] == {"acao": "cima", "vezes": 3}
    assert interpretar_tvbox("abrir o netflix na tv")["parametros"]["acao"] == "netflix"
    assert interpretar_tvbox("mouse na tv")["parametros"]["acao"] == "mouse"
    assert interpretar_tvbox("power na tv")["parametros"]["acao"] == "power"


def test_ve_a_tela_e_toca_o_que_esta_escrito():
    from core.skills.tvbox import achar_na_tela, qual_youtube

    ver = interpretar_tvbox("o que está na tela da tv")
    tocar = interpretar_tvbox("executar o pica pau em tela cheia")
    so_tela = interpretar_tvbox("colocar em tela cheia")

    assert ver["parametros"]["acao"] == "ver_tela"
    assert tocar["parametros"] == {"acao": "tocar", "valor": "pica pau", "tela_cheia": True}
    assert so_tela["parametros"]["acao"] == "expandir"
    brave = interpretar_tvbox("executar o pica pau em tela cheia no brave")
    aparelho = interpretar_tvbox("passar o pica pau no youtube do aparelho")
    assert brave["parametros"]["onde"] == "brave"
    assert aparelho["parametros"]["onde"] == "aplicativo"
    assert qual_youtube("com.google.android.youtube.tv", []) == "aplicativo"
    assert qual_youtube("com.brave.browser", [{"t": "m.youtube.com"}]) == "brave"
    assert qual_youtube("com.brave.browser", [{"t": "Google"}]) == "navegador"
    assert achar_na_tela(
        [{"t": "Pica-Pau em português", "x": 900, "y": 420}],
        "pica pau",
    )["x"] == 900


def test_controles_da_tela_vao_para_a_tv():
    assert detectar("aumentar o volume")["parametros"]["acao"] == "volume_mais"
    assert detectar("abaixa o som")["parametros"]["acao"] == "volume_menos"
    assert detectar("volume no máximo")["parametros"]["acao"] == "volume_max"
    assert detectar("mudo")["parametros"]["acao"] == "mudo"
    assert detectar("ativar o som")["parametros"]["acao"] == "ativar_som"
    assert detectar("minimizar a tela")["parametros"]["acao"] == "minimizar"
    assert detectar("sair da tela cheia")["parametros"]["acao"] == "minimizar"
    assert detectar("voltar")["parametros"]["acao"] == "voltar"
    assert detectar("avançar")["parametros"]["acao"] == "avancar"
    assert detectar("voltar rápido")["parametros"]["acao"] == "retroceder"
    assert detectar("próximo vídeo")["parametros"]["acao"] == "proximo"
    assert detectar("minimizar a janela")["intent"] == "comando_sistema"
    assert detectar("aumentar o volume do pc")["intent"] != "tvbox"
    assert interpretar_tvbox("subir 3 vezes")["parametros"] == {"acao": "cima", "vezes": 3}


def test_minimizar_sai_da_tela_cheia_sem_voltar_a_pagina():
    enviados = []

    def falso(args):
        enviados.append(" ".join(args))
        return 0, "<hierarchy></hierarchy>"

    texto = TvBox(executar=falso).executar("minimizar")

    assert "keyevent 111" in " ".join(enviados)
    assert "Minimizei" in texto


def test_ok_aperta_o_centro():
    enviados = []

    def falso(args):
        enviados.append(args)
        return 0, "device"

    texto = TvBox(executar=falso).executar("ok")
    juntos = " ".join(" ".join(item) for item in enviados)

    assert "23" in juntos
    assert "ok" in texto.lower()


def test_toque_no_texto_da_tela():
    xml = '<node text="Fixar guia" bounds="[32,213][266,235]" />'
    rotulos = [nome for nome, _ in nos_da_tela(xml)]

    assert rotulos == ["Fixar guia"]
