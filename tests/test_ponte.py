import json
import threading
from pathlib import Path

from core.ponte import pedir_analise


def test_comando_que_ela_nao_sabe_vai_para_o_cursor():
    from core.routing.intent_router import comando_sem_regra, detectar

    assert comando_sem_regra("mexe naquela coisa estranha") is True
    assert detectar("mexe naquela coisa estranha") is None
    assert comando_sem_regra("como eu ligo o pc?") is False
    assert detectar("scroll para baixo duas vezes")["intent"] == "tvbox"


def test_a_ponte_devolve_a_acao_e_a_viviane_pode_executar(tmp_path: Path):
    def responder() -> None:
        pedido = tmp_path / "pedido.json"
        for _ in range(20):
            if pedido.exists():
                dados = json.loads(pedido.read_text(encoding="utf-8"))
                (tmp_path / "resposta.json").write_text(
                    json.dumps(
                        {"id": dados["id"], "intent": "tvbox", "parametros": {"acao": "play"}},
                    ),
                    encoding="utf-8",
                )
                return
            threading.Event().wait(0.05)

    threading.Thread(target=responder, daemon=True).start()

    vindo = pedir_analise("pausa isso", pasta=tmp_path, timeout=2, esperar=lambda _s: None)

    assert vindo == {"intent": "tvbox", "parametros": {"acao": "play"}}


def test_acao_inventada_nao_passa(tmp_path: Path):
    def responder() -> None:
        pedido = tmp_path / "pedido.json"
        for _ in range(30):
            if pedido.exists():
                dados = json.loads(pedido.read_text(encoding="utf-8"))
                if "id" in dados:
                    (tmp_path / "resposta.json").write_text(
                        json.dumps({"id": dados["id"], "intent": "formatar_disco", "parametros": {}}),
                        encoding="utf-8",
                    )
                    return
            threading.Event().wait(0.05)

    threading.Thread(target=responder, daemon=True).start()

    assert pedir_analise("apaga tudo", pasta=tmp_path, timeout=2) is None
