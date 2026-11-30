import numpy as np
import pytest

from core.escuta import (
    DetectorPalmas, EscutaContinua, decidir_escuta, eh_lixo, extrair_chamada, interrupcao,
    parece_nome, rascunho_basta,
)


@pytest.mark.parametrize("texto,resto", [
    ("Viviane", ""),
    ("oi Viviane", ""),
    ("Viviane, que horas são?", "que horas são?"),
    ("ei viviane abre o chrome", "abre o chrome"),
    ("Vivian", ""),
    ("Vivi Ane", ""),
    ("Viviani. Qual a previsão do tempo?", "Qual a previsão do tempo?"),
    ("Vivi, abre o chrome", "abre o chrome"),
    ("Vivi a que horas são", "a que horas são"),
    ("Vivian abrir calculadora", "abrir calculadora"),
])
def test_reconhece_o_nome(texto, resto):
    chamou, sobra = extrair_chamada(texto)
    assert chamou
    assert sobra == resto


@pytest.mark.parametrize("texto", [
    "que horas são",
    "oi tudo bem",
    "abre o navegador",
    "vivo na cidade de vitória",
    "o vinagre acabou",
    "a vida vivida foi boa",
    "viver é bom",
])
def test_nao_chama_com_outras_palavras(texto):
    assert extrair_chamada(texto)[0] is False


def test_nome_curto_nao_dispara():
    assert not parece_nome("vi")
    assert not parece_nome("vivo")


def test_filtra_alucinacao_do_whisper():
    assert eh_lixo("Legendas pela comunidade Amara.org")
    assert eh_lixo(" . ")
    assert eh_lixo("ele " * 40)
    assert eh_lixo("o que é " * 12)
    assert not eh_lixo("que horas são")


def test_som_da_tv_nao_vira_comando():
    assert decidir_escuta(True, "Até o dia 5") == (True, "ignorar")
    assert decidir_escuta(True, "Adorei") == (True, "ignorar")
    assert decidir_escuta(True, "Estão de Bai") == (True, "ignorar")
    assert decidir_escuta(True, "E para graças de Deus") == (True, "ignorar")
    assert decidir_escuta(True, "eu vou voltar para casa amanhã cedo viu") == (True, "ignorar")

    assert decidir_escuta(True, "canal 20")[1] == "canal 20"
    assert decidir_escuta(True, "volume 40")[1] == "volume 40"
    # Rascunho torto não passa sozinho — só após refine no ciclo.
    assert decidir_escuta(True, "Volubi 40") == (True, "ignorar")
    assert decidir_escuta(True, "que horas são")[1] == "que horas são"
    assert decidir_escuta(True, "pausa o youtube")[1] == "pausa o youtube"
    assert decidir_escuta(True, "está ouvindo?")[1] == "está ouvindo?"
    assert decidir_escuta(True, "Me fale sobre o livro Necromante")[1] == "Me fale sobre o livro Necromante"
    assert decidir_escuta(True, "O que é isso?") == (True, "ignorar")
    assert rascunho_basta("volume 40")
    assert rascunho_basta("como está sua lógica?")
    assert not rascunho_basta("Volubi 40")


def test_duas_palmas_acordam():
    det = DetectorPalmas()
    ruido = 50.0
    t0 = 1000.0
    # 1ª palma forte: 2 blocos (~60 ms) e queda
    assert det.alimentar(8000, ruido, t0) is False
    assert det.alimentar(8000, ruido, t0 + 0.03) is False
    assert det.alimentar(10, ruido, t0 + 0.06) is False
    # 2ª palma ~0,4 s depois
    assert det.alimentar(8000, ruido, t0 + 0.45) is False
    assert det.alimentar(8000, ruido, t0 + 0.48) is False
    assert det.alimentar(10, ruido, t0 + 0.51) is True


def test_fala_longa_nao_conta_como_palma():
    det = DetectorPalmas()
    ruido = 50.0
    t0 = 2000.0
    for i in range(10):  # ~300 ms sustentado (>5 blocos)
        assert det.alimentar(8000, ruido, t0 + i * 0.03) is False
    assert det.alimentar(10, ruido, t0 + 0.35) is False
    assert det.alimentar(8000, ruido, t0 + 0.60) is False
    assert det.alimentar(8000, ruido, t0 + 0.63) is False
    assert det.alimentar(10, ruido, t0 + 0.66) is False


def test_estalo_fraco_nao_e_palma():
    det = DetectorPalmas()
    ruido = 50.0
    t0 = 3000.0
    # Som de TV / clique fraco abaixo do piso 2200
    assert det.alimentar(900, ruido, t0) is False
    assert det.alimentar(900, ruido, t0 + 0.03) is False
    assert det.alimentar(10, ruido, t0 + 0.06) is False
    assert det.alimentar(900, ruido, t0 + 0.45) is False
    assert det.alimentar(900, ruido, t0 + 0.48) is False
    assert det.alimentar(10, ruido, t0 + 0.51) is False


def test_proximo_enunciado_detecta_duas_palmas():
    escuta = EscutaContinua(ao_estado=lambda e: None, ao_chamar=lambda: None, ao_comando=lambda t: None)
    escuta._rodando = True
    escuta._ruido = 40.0
    for _ in range(5):
        escuta._fila.put(_bloco(10))
    for _ in range(2):
        escuta._fila.put(_bloco(12000))
    for _ in range(12):
        escuta._fila.put(_bloco(10))
    for _ in range(2):
        escuta._fila.put(_bloco(12000))
    for _ in range(12):
        escuta._fila.put(_bloco(10))

    assert escuta._proximo_enunciado(espera_max=2.0, ouvir_palmas=True) == "palmas"


def _bloco(valor: int) -> np.ndarray:
    return np.full(480, valor, dtype=np.int16)


def test_recorta_uma_frase_entre_silencios():
    escuta = EscutaContinua(ao_estado=lambda e: None, ao_chamar=lambda: None, ao_comando=lambda t: None)
    escuta._rodando = True
    for _ in range(20):
        escuta._fila.put(_bloco(10))  # silêncio inicial
    for _ in range(40):
        escuta._fila.put(_bloco(3000))  # ~1,2 s de fala
    for _ in range(40):
        escuta._fila.put(_bloco(10))  # silêncio final

    audio = escuta._proximo_enunciado(espera_max=2.0)

    assert audio is not None
    segundos = len(audio) / 16000
    assert 1.2 <= segundos <= 2.4


def test_enquanto_ela_fala_o_trecho_nao_espera_o_silencio():
    escuta = EscutaContinua(ao_estado=lambda e: None, ao_chamar=lambda: None, ao_comando=lambda t: None)
    escuta._rodando = True
    for _ in range(80):
        escuta._fila.put(_bloco(3000))

    audio = escuta._proximo_enunciado(espera_max=2.0, silencio_fim=0.32, max_dur=1.6)

    assert audio is not None
    assert len(audio) / 16000 <= 1.7


def test_interrupcao_so_corta_no_parar_ou_no_standby():
    assert interrupcao("parar") == "parar"
    assert interrupcao("pare de falar") == "parar"
    assert interrupcao("standby") == "standby"
    assert interrupcao("são 120 canais na lista ao lado") == ""
    assert interrupcao("para que serve isso") == ""


def test_ignora_estalo_curto():
    escuta = EscutaContinua(ao_estado=lambda e: None, ao_chamar=lambda: None, ao_comando=lambda t: None)
    escuta._rodando = True
    for _ in range(10):
        escuta._fila.put(_bloco(10))
    for _ in range(4):
        escuta._fila.put(_bloco(4000))  # 120 ms: estalo
    for _ in range(40):
        escuta._fila.put(_bloco(10))

    assert escuta._proximo_enunciado(espera_max=0.5) is None


def test_uma_chamada_deixa_ela_acordada():
    acordada, acao = decidir_escuta(False, "Viviane")

    assert acordada is True
    assert acao == "armar"

    acordada, acao = decidir_escuta(acordada, "pausa o youtube")

    assert acordada is True
    assert acao == "pausa o youtube"

    acordada, acao = decidir_escuta(acordada, "pode descansar")

    assert acordada is False
    assert acao == "dormir"
    assert decidir_escuta(False, "abre o chrome") == (False, "ignorar")


def test_standby_pede_para_soltar_o_microfone():
    from core.escuta import pede_standby

    assert decidir_escuta(True, "standby") == (False, "standby")
    assert decidir_escuta(True, "fique em standby") == (False, "standby")
    assert decidir_escuta(False, "stand by") == (False, "standby")
    assert decidir_escuta(True, "desligar o microfone") == (False, "standby")
    assert decidir_escuta(True, "O microfone desligado.") == (False, "standby")
    assert decidir_escuta(True, "fecha o microfone") == (False, "standby")
    assert pede_standby("escreva uma mensagem...fique em standby") is True
    assert pede_standby("aumentar o volume") is False
    assert pede_standby("desligar o microfone") is True
    assert pede_standby("O microfone desligado.") is True


def test_digitar_viviane_chama_ela_de_volta():
    assert extrair_chamada("Viviane") == (True, "")
    assert extrair_chamada("viviane role a pagina")[1] == "role a pagina"
