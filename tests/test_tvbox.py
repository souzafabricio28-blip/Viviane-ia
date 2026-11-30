from core.routing.intent_router import detectar
from core.skills.tvbox import TvBox, interpretar_tvbox, nos_da_tela


def test_agendar_desligar_a_tv_nao_aperta_pausa():
    pedido = interpretar_tvbox("agende para desligar a tv em 30 mn")
    assert pedido["parametros"] == {"acao": "agendar", "valor": "30", "onde": "apagar"}
    assert interpretar_tvbox("programar para desligar a tv box em 30 minutos")["parametros"]["onde"] == "desligar"
    assert detectar("agende para desligar a tv em 30 mn")["parametros"]["acao"] == "agendar"
    assert detectar("desligar o computador em 30 minutos")["intent"] == "comando_sistema"


def test_previsao_para_jandira_nao_aperta_pausa():
    from core.skills.clima import cidade_pedida

    frase = "Qual a previsão do tempo para Jandira, São Paulo?"
    lido = interpretar_tvbox(frase + " na tv")
    assert lido is None or lido["parametros"]["acao"] != "play"
    assert detectar(frase)["intent"] == "previsao_tempo"
    assert cidade_pedida(frase) == "Jandira, São Paulo"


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


def test_mute_ingles_vira_mudo():
    assert interpretar_tvbox("mute")["parametros"]["acao"] == "mudo"
    assert interpretar_tvbox("mute o volume")["parametros"]["acao"] == "mudo"
    assert interpretar_tvbox("preciso que mute o volume")["parametros"]["acao"] == "mudo"
    assert interpretar_tvbox("mute na tv")["parametros"]["acao"] == "mudo"
    assert interpretar_tvbox("volume zero")["parametros"]["acao"] == "mudo"
    assert interpretar_tvbox("mudo")["parametros"]["acao"] == "mudo"
    assert interpretar_tvbox("mutar")["parametros"]["acao"] == "mudo"


def test_desligar_microfone_nao_desliga_a_tv():
    assert interpretar_tvbox("desligar o microfone") is None
    assert interpretar_tvbox("O microfone desligado.") is None
    assert interpretar_tvbox("desligar o microfone na tv") is None
    # Continua desligando a caixa só com menção clara à TV.
    assert interpretar_tvbox("desligar a tv box")["parametros"]["acao"] == "desligar"
    assert interpretar_tvbox("desliga a tv")["parametros"]["acao"] == "desligar"


def test_botoes_do_controle():
    assert interpretar_tvbox("ok na tv")["parametros"]["acao"] == "ok"
    assert interpretar_tvbox("mudo na tv box")["parametros"]["acao"] == "mudo"
    assert interpretar_tvbox("deixe a tv muda")["parametros"]["acao"] == "mudo"
    assert interpretar_tvbox("esta ligada a tv box")["parametros"]["acao"] == "status"
    assert interpretar_tvbox("na tvbox")["parametros"]["acao"] == "conectado"
    assert interpretar_tvbox("voltar rapido na tv")["parametros"]["acao"] == "retroceder"
    from core.skills.catalogo_tv import carregar

    canais = carregar().get("canais") or []
    assert interpretar_tvbox("canal 15 na tv")["parametros"] == {"acao": "canal", "valor": canais[14]}
    assert interpretar_tvbox("canal 91")["parametros"]["valor"] == canais[90]
    assert interpretar_tvbox("muda para o canal 12")["parametros"] == {"acao": "canal", "valor": canais[11]}
    assert interpretar_tvbox("vai no canal 7")["parametros"] == {"acao": "canal", "valor": canais[6]}
    assert interpretar_tvbox("quero o cinemax")["parametros"] == {"acao": "canal", "valor": "CINEMAX"}
    assert interpretar_tvbox("vai para o canal globo sp")["parametros"]["valor"] == "GLOBO SP"
    assert interpretar_tvbox("eu quero o canal")["parametros"]["acao"] == "listar_canais"
    assert interpretar_tvbox("ir para o canal cinemax")["parametros"] == {"acao": "canal", "valor": "CINEMAX"}
    assert interpretar_tvbox("qual canal esta na tv")["parametros"]["acao"] == "canal_atual"
    assert interpretar_tvbox("proximo canal na tv")["parametros"]["acao"] == "canal_mais"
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


def test_a_lista_de_canais_espera_a_escolha():
    from core.skills.catalogo_tv import (
        abrir_escolha, carregar, escolher_canal, fechar_escolha, texto_da_lista,
    )

    fechar_escolha()
    try:
        assert interpretar_tvbox("lista os canais")["parametros"]["acao"] == "listar_canais"
        assert interpretar_tvbox("liste os canais")["parametros"]["acao"] == "listar_canais"
        assert interpretar_tvbox("quais canais tem")["parametros"]["acao"] == "listar_canais"
        canais = carregar().get("canais") or []
        texto = texto_da_lista(canais[:3])
        assert texto.startswith("São 3 canais, na lista ao lado.")
        assert "\n1. " in texto
        assert escolher_canal("cinemax") is None
        abrir_escolha()
        assert escolher_canal("20") == canais[19]
        abrir_escolha()
        assert escolher_canal("quero o cinemax") == "CINEMAX"
        abrir_escolha()
        assert escolher_canal("canal do boi") == "CANAL DO BOI"
        abrir_escolha()
        assert escolher_canal("aumentar o volume") is None
        assert escolher_canal("9999") == ""
    finally:
        fechar_escolha()


def test_favoritar_deixa_o_canal_guardado(tmp_path, monkeypatch):
    from core.skills import catalogo_tv
    from core.skills.catalogo_tv import adicionar_favorito, entender_favorito, remover_favorito

    monkeypatch.setattr(catalogo_tv, "arquivo_favoritos", lambda: tmp_path / "favoritos.json")
    assert entender_favorito("favorito") is None
    assert entender_favorito("favoritar canal 28")["valor"] == "DISCOVERY CHANNEL"
    assert entender_favorito("favorita o cinemax") == {"acao": "favoritar_canal", "valor": "CINEMAX"}
    assert entender_favorito("tira o cinemax dos favoritos")["acao"] == "desfavoritar_canal"
    assert adicionar_favorito("CINEMAX") == "Favoritei CINEMAX. Ele ficou na lista ao lado."
    assert remover_favorito("CINEMAX").startswith("Tirei CINEMAX")


def test_a_grade_rola_ate_o_cinemax_sem_pular_o_nome():
    from core.skills.catalogo_tv import pulos_ate

    ordem = [f"CANAL {i}" for i in range(120)]
    ordem[19] = "CINEMAX"
    assert pulos_ate(ordem[111:120], "CINEMAX", ordem) == ("sobe", 7, False)
    assert pulos_ate(ordem[18:27], "CINEMAX", ordem) is None
    assert pulos_ate(ordem[0:8], "CINEMAX", ordem) == ("desce", 1, False)


def test_qualquer_canal_da_copia_e_alcancavel():
    from core.skills.catalogo_tv import carregar, casar_canal, cruzou_o_alvo, pulos_ate

    copia = carregar().get("canais") or []
    assert len(copia) >= 100
    for nome in copia:
        assert casar_canal(nome, copia) == nome
    assert casar_canal("band", copia) == "BAND"
    assert casar_canal("band sports", copia) == "BAND SPORTS"
    assert casar_canal("hbo", copia) == "HBO"
    assert casar_canal("hbo 2", copia) == "HBO2"
    assert casar_canal("globo", copia) == "GLOBO MINAS"
    assert casar_canal("discovery home", copia) == "DISCOVERY HOME&amp;HEALT"

    ordem = [f"C{i:03d}" for i in range(120)]

    def chega(inicio: int, alvo: int, passo: int, pagina: int = 8) -> bool:
        primeira = inicio
        anterior: list[str] = []
        fino = False
        vistos = set()
        for _ in range(16):
            vis = ordem[primeira:primeira + pagina]
            if ordem[alvo] in vis:
                return True
            chave = (primeira, fino)
            if chave in vistos:
                return False
            vistos.add(chave)
            if anterior and cruzou_o_alvo(anterior, vis, ordem[alvo], ordem):
                fino = True
                primeira += -4 if primeira > alvo else 4
                primeira = max(0, min(primeira, len(ordem) - pagina))
                anterior = vis
                continue
            pulo = pulos_ate(vis, ordem[alvo], ordem, fino)
            if pulo is None:
                return False
            direcao, vezes, curto = pulo
            delta = vezes * (4 if curto else passo)
            anterior = vis
            if direcao == "desce":
                primeira = min(primeira + delta, len(ordem) - pagina)
            else:
                primeira = max(0, primeira - delta)
        return False

    for passo in (8, 9, 10):
        for inicio in (0, 40, 80, 111):
            for alvo in range(120):
                assert chega(inicio, alvo, passo), (passo, inicio, alvo)


def test_copia_reconhece_o_nome_do_canal():
    from core.skills.catalogo_tv import canais_visiveis, casar_canal

    xml = (
        '<node class="android.widget.LinearLayout" clickable="true" focused="true" '
        'bounds="[897,49][1239,127]">'
        '<node resource-id="com.gnet.stonetv:id/txtNome" text="HBO FAMILY" bounds="[1,1][2,2]" />'
        "</node>"
        '<node class="android.widget.LinearLayout" clickable="true" focused="false" '
        'bounds="[910,132][1226,204]">'
        '<node resource-id="com.gnet.stonetv:id/txtNome" text="CINEMAX" bounds="[1,1][2,2]" />'
        "</node>"
    )
    visiveis = canais_visiveis(xml)
    assert [item["nome"] for item in visiveis] == ["HBO FAMILY", "CINEMAX"]
    assert visiveis[0]["focado"] is True
    assert casar_canal("cinemax", ["HBO FAMILY", "CINEMAX HD", "CINEMAX"]) == "CINEMAX"
    from core.skills.tvbox import indice_do_percent, percent_do_indice

    assert [indice_do_percent(n) for n in (0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100)] == [
        0, 2, 3, 5, 6, 8, 9, 11, 12, 14, 15,
    ]
    assert percent_do_indice(0) == 0
    assert percent_do_indice(15) == 100
    assert interpretar_tvbox("volume 40 na tv")["parametros"] == {"acao": "volume_set", "valor": "40"}
    assert interpretar_tvbox("volume em 35%")["parametros"]["valor"] == "35"
    assert interpretar_tvbox("volume 10")["parametros"]["valor"] == "10"
    assert interpretar_tvbox("volume 12")["parametros"]["valor"] == "10"
    assert interpretar_tvbox("volume 13")["parametros"]["valor"] == "15"
    from core.skills.tvbox import _degrau

    assert [_degrau(n) for n in (0, 5, 7, 10, 15, 100)] == [0, 5, 5, 10, 15, 100]
    from core.skills.tvbox import indice_do_passo

    assert indice_do_passo(15, anterior=10, indice_anterior=2) == 3
    assert indice_do_passo(20, anterior=15, indice_anterior=3) == 4
    assert indice_do_passo(10, anterior=15, indice_anterior=3) == 2
    assert indice_do_passo(15, anterior=15, indice_anterior=3) == 3
    assert interpretar_tvbox("aumentar oo volum da tv box")["parametros"]["acao"] == "volume_mais"
    assert interpretar_tvbox("baixar volume na tv")["parametros"]["acao"] == "volume_menos"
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


def test_agenda_guarda_a_hora_e_dispara_quando_chega(tmp_path, monkeypatch):
    from datetime import datetime

    from core.skills.agenda_tv import cancelar, marcar, vencer

    monkeypatch.setattr("core.skills.agenda_tv.settings.data_dir", tmp_path)
    agora = datetime(2026, 11, 16, 2, 40, 0)

    texto = marcar("apagar", 30, agora=agora)

    assert "03:10" in texto
    assert vencer(agora=agora) == []
    assert vencer(agora=datetime(2026, 11, 16, 3, 10, 0))[0]["acao"] == "apagar"
    assert vencer(agora=datetime(2026, 11, 16, 3, 11, 0)) == []
    marcar("apagar", 10, agora=agora)
    assert cancelar() == "Cancelei o horário de desligar a TV."
    assert cancelar() == "Não tinha horário marcado para a TV."


def test_volume_mais_muda_o_som_quando_o_numero_cairia_no_mesmo(tmp_path, monkeypatch):
    estado = {"indice": 2}

    def falso(args):
        comando = args[-1] if args else ""
        if "--get" in comando:
            return 0, f"volume is {estado['indice']} in range [0..15]"
        if "--set" in comando:
            estado["indice"] = int(comando.rsplit("--set", 1)[1].strip().split()[0])
            return 0, ""
        return 0, ""

    monkeypatch.setattr(TvBox, "_arquivo_nivel", lambda self: tmp_path / "volume.json")
    caixa = TvBox(executar=falso)
    caixa._guardar_nivel(10, 2)

    assert caixa.ajustar_volume(5) == "Volume da TV em 15."
    assert estado["indice"] == 3
    assert caixa.ajustar_volume(5) == "Volume da TV em 20."
    assert estado["indice"] == 4
    assert caixa.ajustar_volume(-5) == "Volume da TV em 15."
    assert estado["indice"] == 3


def test_resolver_host_prefere_rpc_com_eth0(tmp_path, monkeypatch):
    from core.skills import tvbox as mod

    monkeypatch.setattr(mod, "_arquivo_host", lambda: tmp_path / "host.json")

    def falso(args):
        joined = " ".join(args)
        if args[:1] == ["connect"]:
            return 0, "connected"
        if "get-state" in joined:
            return 0, "device"
        if "ro.product.model" in joined:
            if "192.168.2.114" in joined:
                return 0, "RPCplus"
            return 0, "Outro"
        if "ip -o -4 addr" in joined:
            if "192.168.2.114" in joined:
                return 0, "2: eth0    inet 192.168.2.114/24"
            return 0, "3: wlan0    inet 192.168.2.103/24"
        return 0, ""

    caixa = TvBox(host="192.168.2.100", executar=falso)
    assert caixa.resolver_host(forcar=True) == "192.168.2.114"
    assert (tmp_path / "host.json").read_text(encoding="utf-8").find("192.168.2.114") >= 0
