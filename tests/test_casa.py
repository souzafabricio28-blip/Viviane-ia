import json

from core.skills.casa import anotar_canal, anotar_imagem, anotar_som, falar_agora, falar_aparelho, falar_som
from core.skills.tvbox import interpretar_tvbox


def test_casa_lembra_canal_som_e_imagem(tmp_path, monkeypatch):
    monkeypatch.setattr("core.skills.casa.settings.data_dir", tmp_path)
    monkeypatch.setattr("core.skills.catalogo_tv.settings.data_dir", tmp_path)
    pasta = tmp_path / "tvbox"
    pasta.mkdir()
    (pasta / "catalogo.json").write_text(
        json.dumps({"canais": ["CINEMAX"] * 19 + ["CINEMAX"]}),
        encoding="utf-8",
    )
    canais = ["OUTRO"] * 19 + ["CINEMAX"]
    (pasta / "catalogo.json").write_text(json.dumps({"canais": canais}), encoding="utf-8")

    anotar_canal("CINEMAX")
    anotar_som(40)
    anotar_imagem("apagada")

    assert falar_agora() == "Na tela está o canal 20, CINEMAX."
    assert falar_som() == "O volume da TV está em 40."
    assert "apagada" in falar_aparelho()
    assert "Não tem horário marcado" in falar_aparelho()


def test_pergunta_da_casa_nao_abre_a_grade():
    assert interpretar_tvbox("qual o volume da tv")["parametros"]["acao"] == "som_atual"
    assert interpretar_tvbox("a imagem esta apagada")["parametros"]["acao"] == "aparelho"
    assert interpretar_tvbox("para quando esta agendado o desligamento da tv")["parametros"]["acao"] == "aparelho"
    assert interpretar_tvbox("qual canal esta na tv")["parametros"]["acao"] == "canal_atual"
    assert interpretar_tvbox("volume 40 na tv")["parametros"]["acao"] == "volume_set"
