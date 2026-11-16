from core.banco_comandos import BancoComandos


def test_comando_dos_dois_pergunta(tmp_path):
    banco = BancoComandos(tmp_path)

    volume = banco.decidir("aumentar o volume")
    tela = banco.decidir("colocar em tela cheia")
    sair = banco.decidir("sair da tela cheia")

    assert volume is not None and volume.tv_acao == "volume_mais"
    assert volume.pc_acao == "aumentar volume"
    assert tela is not None and tela.tv_acao == "expandir"
    assert tela.pc_acao == "tela cheia"
    assert sair is not None and sair.pc_acao == "sair tela cheia"
    assert banco.decidir("voltar") is not None
    assert banco.decidir("avançar") is not None
    assert banco.decidir("pausa") is not None


def test_frase_que_ja_diz_o_aparelho_nao_pergunta(tmp_path):
    banco = BancoComandos(tmp_path)

    assert banco.decidir("aumentar o volume na tv") is None
    assert banco.decidir("aumentar o volume do pc") is None
    assert banco.decidir("minimizar a janela") is None
    assert banco.decidir("dar play no video") is None
    assert banco.decidir("abrir o youtube") is None
    assert banco.decidir("desligar o pc") is None


def test_resposta_curta_escolhe_o_aparelho(tmp_path):
    banco = BancoComandos(tmp_path)

    assert banco.escolha("na tv box") == "tv"
    assert banco.escolha("na TVBOX.") == "tv"
    assert banco.escolha("no computador") == "pc"
    assert banco.decidir("de play no mw informatica") is None
    assert banco.escolha("os dois") == "ambos"
    assert banco.escolha("aumentar o volume") is None


def test_o_banco_grava_e_rele_na_hora(tmp_path):
    BancoComandos(tmp_path)
    de_novo = BancoComandos(tmp_path)

    assert de_novo.decidir("mudo").grupo == "mudo"
    assert (tmp_path / "comandos.db").exists()
