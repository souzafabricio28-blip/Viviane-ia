import json

from core.blocos.mesa import contexto, resposta_pronta
from core.skills.casa import anotar_canal, anotar_som


def _casa(tmp_path, monkeypatch):
    monkeypatch.setattr("core.skills.casa.settings.data_dir", tmp_path)
    monkeypatch.setattr("core.skills.catalogo_tv.settings.data_dir", tmp_path)
    pasta = tmp_path / "tvbox"
    pasta.mkdir()
    canais = ["OUTRO"] * 19 + ["CINEMAX"]
    (pasta / "catalogo.json").write_text(json.dumps({"canais": canais}), encoding="utf-8")
    anotar_canal("CINEMAX")
    anotar_som(40)


def test_dois_comodos_na_mesma_frase(tmp_path, monkeypatch):
    _casa(tmp_path, monkeypatch)
    texto = resposta_pronta("que canal está e qual o volume")
    assert "canal 20, CINEMAX" in texto
    assert "volume da TV está em 40" in texto


def test_comando_com_numero_nao_vira_consulta(tmp_path, monkeypatch):
    _casa(tmp_path, monkeypatch)
    assert resposta_pronta("volume 10 na tv") == ""
    assert resposta_pronta("canal 20") == ""


def test_conversa_enxerga_o_que_a_acao_anotou(tmp_path, monkeypatch):
    _casa(tmp_path, monkeypatch)
    texto = contexto()
    assert "CINEMAX" in texto
    assert "40" in texto
