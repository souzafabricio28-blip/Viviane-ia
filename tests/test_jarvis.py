"""Testes do pacote JARVIS incorporado à Viviane."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.skills import jarvis as j


def test_entender_presenca():
    r = j.entender("Viviane, você está aí?")
    assert r is not None
    assert r["intent"] == "jarvis"
    assert r["parametros"]["acao"] == "presenca"


def test_entender_piada():
    r = j.entender("conte uma piada")
    assert r and r["parametros"]["acao"] == "piada"


def test_entender_wikipedia():
    r = j.entender("wikipedia Iron Man")
    assert r and r["parametros"]["acao"] == "wikipedia"
    assert "iron" in r["parametros"]["query"]


def test_entender_youtube():
    r = j.entender("buscar no youtube coding for kids")
    assert r and r["parametros"]["acao"] == "youtube"
    assert "coding" in r["parametros"]["query"]


def test_entender_mapa():
    r = j.entender("mapa de São Paulo")
    assert r and r["parametros"]["acao"] == "mapa"
    assert "paulo" in j._sem_acento(r["parametros"]["lugar"])


def test_lembrar_e_recordar(tmp_path, monkeypatch):
    memo = tmp_path / "memo.txt"
    monkeypatch.setattr(j, "_MEMORIA", memo)
    assert "Anotado" in j.executar({"acao": "lembrar", "texto": "comprar tinta"})
    assert "comprar tinta" in j.executar({"acao": "recordar"})


def test_sigla():
    texto = j.executar({"acao": "sigla"})
    assert "V.I.V.I.A.N.E" in texto
    assert "J.A.R.V.I.S" in texto


def test_saudacao():
    s = j.saudacao_jarvis("Fabricio")
    assert "Fabricio" in s
    assert "Viviane" in s


def test_abrir_site(monkeypatch):
    abertos: list[str] = []
    monkeypatch.setattr(j.webbrowser, "open", lambda url: abertos.append(url))
    msg = j.executar({"acao": "abrir_site", "site": "github"})
    assert "github" in msg.lower()
    assert abertos and "github.com" in abertos[0]


def test_inteligencia_prioriza_jarvis():
    from core.blocos.humano import ler_frase
    from core.blocos.inteligencia import decidir

    class Fake:
        def detectar_intencao(self, _c):
            return {"intent": "conversa"}

    out = decidir(Fake(), "conte uma piada", ler_frase("conte uma piada"), None, lambda: None, usar_banco=False)
    assert out["intent"] == "jarvis"
    assert out["parametros"]["acao"] == "piada"
