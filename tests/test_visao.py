from core.routing.intent_router import detectar
from core.skills.visao import descrever_tela


def test_descreve_a_janela_e_o_texto():
    texto = descrever_tela(
        "Bloco de notas",
        [{"t": "lista de compras"}, {"t": "lista de compras"}, {"t": "leite"}],
    )

    assert "Bloco de notas" in texto
    assert "lista de compras" in texto
    assert "leite" in texto


def test_a_tela_sem_aviso_e_a_da_tv():
    from core.skills.tvbox import linhas_da_interface

    tv = detectar("o que está na tela")
    pc = detectar("o que está na tela do computador")
    arquivo = detectar("executar o arquivo lista na tv")

    assert tv["intent"] == "tvbox"
    assert tv["parametros"]["acao"] == "ver_tela"
    assert pc["intent"] == "analisar_ecra"
    assert arquivo["parametros"]["acao"] == "tocar"
    assert arquivo["parametros"]["valor"] == "lista"
    itens = linhas_da_interface(
        '<node text="lista.mp4" bounds="[10,20][110,80]" />'
    )
    assert itens == [{"t": "lista.mp4", "x": 60, "y": 50}]


def test_tela_vazia_avisa():
    assert descrever_tela("", []) == "Não consegui ler a tela do computador."
