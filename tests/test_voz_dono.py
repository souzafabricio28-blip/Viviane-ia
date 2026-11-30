import numpy as np

from core.skills.voz_dono import (
    TEXTO_CADASTRO,
    extrair_perfil,
    fundir_perfis,
    pede_cadastrar_voz,
    pede_finalizar_cadastro_voz,
    mesma_voz,
    salvar_perfil,
    tem_perfil,
)


def test_texto_cadastro_tem_conteudo_util():
    assert "Viviane" in TEXTO_CADASTRO
    assert "um, dois, três" in TEXTO_CADASTRO
    assert len(TEXTO_CADASTRO) > 120
    # O comando de finalizar fica fora do texto de leitura.
    assert "pode gravar e guardar" not in TEXTO_CADASTRO.lower()


def test_pede_cadastrar_voz():
    assert pede_cadastrar_voz("cadastrar minha voz")
    assert pede_cadastrar_voz("quero gravar a voz")
    assert pede_cadastrar_voz("registrar minha voz")
    assert not pede_cadastrar_voz("volume 10")
    assert not pede_cadastrar_voz("desligar a tv box")
    assert not pede_cadastrar_voz("pode gravar e guardar a minha voz no banco")


def test_pede_finalizar_cadastro_voz():
    assert pede_finalizar_cadastro_voz("pode gravar e guardar a minha voz no banco")
    assert pede_finalizar_cadastro_voz("guardar a minha voz no banco")
    assert pede_finalizar_cadastro_voz("terminei a voz")
    assert not pede_finalizar_cadastro_voz("cadastrar minha voz")
    assert not pede_finalizar_cadastro_voz("volume 10")


def test_pede_sintetizar_voz():
    from core.skills.voz_dono import pede_sintetizar_voz

    assert pede_sintetizar_voz("sintetizar minha voz")
    assert pede_sintetizar_voz("melhorar o reconhecimento de voz")
    assert pede_sintetizar_voz("fortalecer a voz")
    assert not pede_sintetizar_voz("cadastrar minha voz")


def test_sintetizar_voz_dono(tmp_path, monkeypatch):
    from core.skills import voz_dono as mod

    monkeypatch.setattr(mod, "_db", lambda: tmp_path / "voz_dono.db")
    monkeypatch.setattr(mod, "_wav_cadastro", lambda: tmp_path / "dono_cadastro.wav")
    monkeypatch.setattr(mod.settings, "data_dir", tmp_path)

    audio = _fala_sintetica(7, 6.0)
    mod.gravar_amostra_wav(audio, destino=tmp_path / "dono_cadastro.wav")
    mod.salvar_perfil(mod.extrair_perfil(audio), amostras=1)

    resultado = mod.sintetizar_voz_dono(variacoes=12)
    assert resultado["ok"] is True
    assert resultado["sinteticas"] >= 12
    assert resultado["amostras"] > 12
    assert mod.tem_perfil()


def _fala_sintetica(semente: int, segundos: float = 3.0, taxa: int = 16000) -> np.ndarray:
    rng = np.random.default_rng(semente)
    n = int(taxa * segundos)
    t = np.linspace(0, segundos, n, endpoint=False)
    base = 90 + (semente % 7) * 35
    onda = (
        0.35 * np.sin(2 * np.pi * base * t)
        + 0.18 * np.sin(2 * np.pi * (base * 2.1) * t)
        + 0.08 * np.sin(2 * np.pi * (base * 3.3) * t)
        + 0.05 * rng.normal(0, 1, n)
    )
    # Formantes diferentes por semente (simula falantes distintos).
    for k, ganho in enumerate((0.12, 0.09, 0.06), start=1):
        onda += ganho * np.sin(2 * np.pi * (base * (1.6 + 0.4 * k + semente * 0.07)) * t)
    onda = onda / (np.max(np.abs(onda)) + 1e-9)
    return (onda * 12000).astype(np.int16)


def test_perfil_diferencia_vozes(tmp_path, monkeypatch):
    from core.skills import voz_dono as mod

    monkeypatch.setattr(mod, "_db", lambda: tmp_path / "voz_dono.db")

    dono = _fala_sintetica(1, 4.0)
    outro = _fala_sintetica(99, 4.0)
    perfil = extrair_perfil(dono)
    salvar_perfil(perfil, amostras=1)
    assert tem_perfil()

    ok_igual, score_igual = mesma_voz(dono)
    ok_outro, score_outro = mesma_voz(outro, limiar=0.95)
    assert ok_igual
    assert score_igual > score_outro
    assert score_igual >= 0.90
    assert not ok_outro


def test_sem_perfil_aceita_qualquer_voz(tmp_path, monkeypatch):
    from core.skills import voz_dono as mod

    monkeypatch.setattr(mod, "_db", lambda: tmp_path / "voz_vazio.db")
    ok, score = mesma_voz(_fala_sintetica(3))
    assert ok is True
    assert score == 1.0


def test_fundir_perfis():
    a = extrair_perfil(_fala_sintetica(2, 2.0))
    b = extrair_perfil(_fala_sintetica(2, 2.5))
    fundido = fundir_perfis([a, b])
    assert fundido.shape == a.shape
    assert abs(np.linalg.norm(fundido) - 1.0) < 1e-5
