import pytest

from core.routing.intent_router import detectar
from core.skills import pc_control
from core.skills.pc_control import ControladorPC, normalizar_acao_sistema


@pytest.fixture()
def comandos(monkeypatch):
    """Captura o que seria executado, sem desligar nada de verdade."""
    executados: list[str] = []
    monkeypatch.setattr(pc_control.subprocess, "Popen", lambda cmd, **kw: executados.append(cmd))
    monkeypatch.setattr(pc_control, "falar", lambda *a, **k: None)
    return executados


@pytest.mark.parametrize("acao,comando,esperado", [
    ("desligar", "desliga o pc", "desligar pc"),
    ("desliga", "Desligue o computador", "desligar pc"),
    ("desligar o computador", "", "desligar pc"),
    ("desligar pc agora", "", "desligar agora"),
    ("desligar em 30 minutos", "", "desligar em 30 minutos"),
    ("desligar o pc em 2 horas", "", "desligar em 120 minutos"),
    ("bloquear", "", "bloquear tela"),
    ("reinicie o computador", "", "reiniciar computador"),
    ("fechar a janela", "", "fechar janela"),
    ("maximizar_tela", "preciso que voce maximize a tela", "maximizar janela"),
    ("maximize a tela", "", "maximizar janela"),
    ("minimizar_janela", "", "minimizar janela"),
    ("restaurar_janela", "", "restaurar janela"),
    ("esvaziar_lixeira", "", "esvaziar lixeira"),
    ("limpar a lixeira", "", "esvaziar lixeira"),
    ("desligar o monitor", "", "desligar monitor"),
    ("copiar", "", "copiar"),
    ("tela cheia", "", "tela cheia"),
    ("sair da tela cheia", "", "sair tela cheia"),
])
def test_normaliza_acao(acao, comando, esperado):
    assert normalizar_acao_sistema(acao, comando) == esperado


def test_desligar_sozinho_sem_citar_o_pc_nao_desliga():
    assert normalizar_acao_sistema("desligar", "desliga isso") == ""


def test_comando_powershell_nao_e_alterado():
    assert normalizar_acao_sistema("executar Get-Date | Out-String") == "executar get-date | out-string"


@pytest.mark.parametrize("acao,comando", [
    ("desligar", "desliga o pc"),
    ("desligar pc", ""),
    ("desligue", "desligue o computador"),
])
def test_desligar_dispara_shutdown(comandos, acao, comando):
    assert ControladorPC().executar_comando_sistema(acao, comando) is True
    assert comandos == ["shutdown /s /t 30"]


def test_desligar_agora_e_timer(comandos):
    pc = ControladorPC()
    pc.executar_comando_sistema("desligar agora")
    pc.executar_comando_sistema("desligar em 10 minutos")
    assert comandos == ["shutdown /s /t 5", "shutdown /s /t 600"]


def test_acao_desconhecida_nao_executa_nada(comandos):
    assert ControladorPC().executar_comando_sistema("dancar") is False
    assert comandos == []


@pytest.mark.parametrize("frase", ["desliga o pc", "desligue o computador", "desligar a máquina", "Desligar o PC."])
def test_router_entende_desligar_o_pc(frase):
    r = detectar(frase)
    assert r and r["intent"] == "comando_sistema"
    assert normalizar_acao_sistema(r["parametros"]["acao"], frase) == "desligar pc"


def test_maximizar_tela_chama_a_janela_da_frente(monkeypatch):
    chamadas: list[bool] = []
    monkeypatch.setattr(pc_control, "maximizar_janela_ativa", lambda: chamadas.append(True) or True)
    monkeypatch.setattr(pc_control, "falar", lambda *a, **k: None)
    assert ControladorPC().executar_comando_sistema("maximizar_tela", "maximize a tela") is True
    assert chamadas == [True]


@pytest.mark.parametrize("frase,acao", [
    ("minimiza a janela", "minimizar janela"),
    ("restaura a janela", "restaurar janela"),
    ("esvaziar a lixeira", "esvaziar lixeira"),
    ("desligar o monitor", "desligar monitor"),
    ("copia isso", "copiar"),
    ("cola isso", "colar"),
    ("aumentar o zoom", "aumentar zoom"),
    ("minimiza a janela", "minimizar janela"),
])
def test_router_entende_comandos_de_pc(frase, acao):
    r = detectar(frase)
    assert r and r["intent"] == "comando_sistema"
    assert normalizar_acao_sistema(r["parametros"]["acao"], frase) == acao


def test_atalhos_de_teclado_nao_mexem_no_pc(monkeypatch):
    teclas: list[str] = []
    monkeypatch.setattr(pc_control, "falar", lambda *a, **k: None)
    monkeypatch.setattr(pc_control.keyboard, "send", lambda combo: teclas.append(combo))
    monkeypatch.setattr(pc_control.subprocess, "Popen", lambda *a, **k: None)
    pc = ControladorPC()
    assert pc.executar_comando_sistema("copiar") is True
    assert pc.executar_comando_sistema("nova aba") is True
    assert pc.executar_comando_sistema("esvaziar_lixeira") is True
    assert teclas == ["ctrl+c", "ctrl+t"]


def test_esvaziar_lixeira_chama_o_windows(monkeypatch):
    chamadas: list[list[str]] = []
    monkeypatch.setattr(pc_control, "falar", lambda *a, **k: None)
    monkeypatch.setattr(pc_control.subprocess, "Popen", lambda cmd, **kw: chamadas.append(cmd))
    assert ControladorPC().executar_comando_sistema("limpar a lixeira") is True
    assert any("Clear-RecycleBin" in " ".join(cmd) for cmd in chamadas)


def test_router_entende_maximizar_a_tela():
    r = detectar("Preciso que você maximize a tela.")
    assert r and r["intent"] == "comando_sistema"
    assert normalizar_acao_sistema(r["parametros"]["acao"], "Preciso que você maximize a tela.") == "maximizar janela"


def test_router_nao_desliga_pc_para_a_luz():
    r = detectar("desliga a luz da sala")
    assert not r or r["intent"] != "comando_sistema"
