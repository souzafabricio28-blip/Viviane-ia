from core.blocos.aprendizagem import Aprendizagem
from core.blocos.banco import Banco
from core.blocos.humano import ler_frase, resto_da_correcao
from core.blocos.inteligencia import bloco_da_intent, decidir


def test_humano_separa_fala_solta_de_pedido():
    narracao = ler_frase(
        "então agora rapaziada eu vou passar os cabos aqui né vamos com os cabos sapos aqui esse ficou bonito"
    )
    pedido = ler_frase("baixe o livro completo")
    pergunta = ler_frase("me conte a historia toda")

    assert narracao.ato == "narracao"
    assert pedido.ato == "pedido"
    assert pergunta.ato == "pergunta"
    assert ler_frase("cinemax").ato == "pedido"
    assert ler_frase("quero o globo sp").ato == "pedido"
    assert ler_frase("oi").ato == "narracao"
    assert ler_frase("volume 10").ato == "pedido"
    assert ler_frase("mute").ato == "pedido"
    assert ler_frase("preciso que mute o volume").ato == "pedido"


def test_canal_91_nao_repete_o_canal_1(tmp_path):
    from core.blocos.banco import Banco, _nucleo
    from core.skills.catalogo_tv import entender_canal

    assert entender_canal("Escreva uma mensagem...canal 91")["valor"] == "SPACE"
    assert "91" in _nucleo("escreva uma mensagem canal 91")
    banco = Banco(tmp_path)
    banco.guardar(
        "escreva uma mensagem...canal 1", "acao", "acoes", "tvbox",
        {"acao": "canal", "valor": "1"}, "Troquei para o canal ADULT SWIN.",
    )
    assert banco.achar("escreva uma mensagem...canal 91") is None


def test_inteligencia_nao_manda_narracao_para_a_ponte(tmp_path):
    chamadas = []

    class Cerebro:
        def detectar_intencao(self, comando):
            chamadas.append(comando)
            return {"intent": "nao_entendi", "parametros": {}}

    leitura = ler_frase("rapaziada eu vou deixar esses cabos aqui mesmo ficou mais bonito assim olha")
    memoria = Aprendizagem(tmp_path)
    vindo = decidir(Cerebro(), "fala solta", leitura, memoria, lambda: chamadas.append("ponte"))

    assert vindo["bloco"] == "humano"
    assert vindo["intent"] == "conversa"
    assert chamadas == []

    canal = decidir(Cerebro(), "quero o cinemax", ler_frase("quero o cinemax"), memoria, lambda: chamadas.append("ponte"))
    assert canal["intent"] == "tvbox"
    assert canal["parametros"]["valor"] == "CINEMAX"
    assert chamadas == []


def test_aprendizagem_repete_uma_acao_que_ja_deu_certo(tmp_path):
    memoria = Aprendizagem(tmp_path)
    memoria.gravar(
        "dar play no mw informatica", "pedido", "tocar", "acoes", "tvbox", "abri",
        {"acao": "tocar", "valor": "mw informatica"},
    )

    achado = memoria.parecido("dar play no mw informatica de novo")
    assert achado["intent"] == "tvbox"
    assert achado["parametros"]["valor"] == "mw informatica"
    assert bloco_da_intent("buscar_web") == "busca"
    assert bloco_da_intent("tvbox") == "acoes"


def test_porque_no_meio_da_fala_nao_vira_pergunta():
    frase = "eu vou deixar os cabos assim porque ficou mais bonito e o caminho aqui na mesa ficou livre pra passar"
    assert ler_frase(frase).ato == "narracao"
    assert resto_da_correcao("não era isso") == ""
    assert resto_da_correcao("não, aumenta o volume na tv") == "aumenta o volume na tv"


def test_banco_devolve_comando_e_busca_guardados(tmp_path):
    banco = Banco(tmp_path)
    banco.guardar(
        "aumentar o volume na tv", "acao", "acoes", "tvbox",
        {"acao": "volume_mais"}, "aumentei",
    )
    banco.guardar("qual a capital do brasil", "busca", "busca", "conversa", {}, "Brasília")

    comando = banco.achar("aumentar o volume na tv")
    assert comando["intent"] == "tvbox"
    assert comando["parametros"]["acao"] == "volume_mais"
    assert banco.achar("qual a capital do brasil")["conteudo"] == "Brasília"

    banco.armar_substituicao()
    banco.guardar("diminuir o volume na tv", "acao", "acoes", "tvbox", {"acao": "volume_menos"}, "baixei")
    assert banco.achar("qual a capital do brasil") is None
    assert banco.achar("diminuir o volume na tv")["conteudo"] == "baixei"
    assert banco.achar("aumentar o volume na tv")["parametros"]["acao"] == "volume_mais"


def test_inteligencia_usa_o_banco_antes_de_pensar(tmp_path):
    class Cerebro:
        def detectar_intencao(self, comando):
            raise AssertionError(comando)

    banco = Banco(tmp_path)
    banco.guardar(
        "aumentar o volume na tv", "acao", "acoes", "tvbox",
        {"acao": "volume_mais"}, "aumentei",
    )
    leitura = ler_frase("aumentar o volume na tv")
    vindo = decidir(Cerebro(), "aumentar o volume na tv", leitura, Aprendizagem(tmp_path), lambda: None, banco=banco)

    assert vindo["origem"] == "banco"
    assert vindo["parametros"]["acao"] == "volume_mais"


def test_inteligencia_pergunta_o_aparelho_antes_do_modelo(tmp_path):
    class Cerebro:
        def detectar_intencao(self, comando):
            raise AssertionError(comando)

    class Caixa:
        _espera_aparelho = None

    caixa = Caixa()
    leitura = ler_frase("aumentar o volume")
    vindo = decidir(
        Cerebro(), "aumentar o volume", leitura, Aprendizagem(tmp_path), lambda: None,
        banco=Banco(tmp_path), assistente=caixa,
    )

    assert vindo["intent"] == "perguntar_aparelho"
    assert caixa._espera_aparelho is not None


def test_parte_varios_comandos_na_ordem():
    from core.blocos.varios import partir_comandos
    from core.skills.catalogo_tv import carregar
    from core.skills.tvbox import interpretar_tvbox

    assert partir_comandos("canal 20 volume 10") == ["canal 20", "volume 10"]
    assert partir_comandos("volume 10 canal 20") == ["volume 10", "canal 20"]
    assert partir_comandos("canal 20, volume 10") == ["canal 20", "volume 10"]
    assert partir_comandos("canal 20 e volume 10") == ["canal 20", "volume 10"]
    assert partir_comandos("abre o netflix e aumenta o volume") == ["abre o netflix", "aumenta o volume"]
    assert partir_comandos("liste os canais") == []
    assert partir_comandos("proximo canal") == []
    canais = carregar().get("canais") or []
    canal = interpretar_tvbox("canal 20")
    volume = interpretar_tvbox("volume 10")
    assert canal["parametros"]["valor"] == canais[19]
    assert volume["parametros"] == {"acao": "volume_set", "valor": "10"}


def test_executa_canal_e_volume_juntos(tmp_path, monkeypatch):
    from core.actions.context import ActionContext
    from core.blocos.orquestrador import atender
    from core.routing.intent_router import detectar

    feitos = []

    class Caixa:
        def executar(self, acao, vezes=1, valor="", tela_cheia=False, onde=""):
            feitos.append((acao, str(valor)))
            if acao == "canal":
                return f"Troquei para o canal {valor}."
            return f"Volume da TV em {valor}%."

    monkeypatch.setattr("core.skills.tvbox.TvBox", Caixa)

    class Cerebro:
        def detectar_intencao(self, comando):
            return detectar(comando) or {"intent": "nao_entendi", "parametros": {}}

        def processar(self, comando):
            return ""

    class Assistente:
        def __init__(self):
            self._destino_fixo = "tv"
            self.cerebro = Cerebro()
            self.conhecimento = None

        def _contexto(self, comando, params, falar_resposta=True):
            return ActionContext(intent="tvbox", comando=comando, params=params, cerebro=self.cerebro)

        def _falar_se_ativo(self, texto, falar_resposta=True):
            return None

    texto = atender(
        Assistente(),
        "canal 20 volume 10",
        falar_resposta=False,
        memoria=Aprendizagem(tmp_path / "mem"),
        banco=Banco(tmp_path / "banco"),
    )

    assert feitos == [("canal", "CINEMAX"), ("volume_set", "10")]
    assert "CINEMAX" in texto
    assert "10%" in texto


def test_licao_de_conversa_nao_fica_so_na_tv(tmp_path):
    from core.blocos.humano import Leitura
    from core.blocos.inteligencia import decidir
    from core.blocos.orquestrador import _lembrar

    banco = Banco(tmp_path)
    memoria = Aprendizagem(tmp_path)

    class Conhecimento:
        def __init__(self):
            self.itens = []

        def adicionar(self, titulo, conteudo, bloco_nome="Geral", tags="", fonte=""):
            self.itens.append((bloco_nome, titulo, conteudo))
            return 1

    class Assistente:
        def __init__(self):
            self.conhecimento = Conhecimento()

    class Cerebro:
        def detectar_intencao(self, _comando):
            return {"intent": "nao_entendi", "parametros": {}}

    frase = "qual o nome do meu cachorro"
    resposta = "O seu cachorro se chama Tobi."
    assistente = Assistente()
    _lembrar(
        banco, memoria, frase, Leitura("pergunta", "entender"),
        "humano", "conversa", {}, resposta, False, {}, assistente=assistente,
    )

    assert assistente.conhecimento.itens[0][0] == "Geral"
    assert banco.achar(frase)["conteudo"].startswith("O seu cachorro")
    de_novo = decidir(
        Cerebro(), "qual o nome do cachorro", Leitura("pergunta", "entender"),
        memoria, lambda: None, banco=banco,
    )
    assert de_novo.get("resposta", "").startswith("O seu cachorro")


def test_apagar_tira_do_banco_e_do_bloco(tmp_path):
    banco = Banco(tmp_path)
    memoria = Aprendizagem(tmp_path)
    banco.guardar(
        "desligue a imagem", "acao", "acoes", "tvbox",
        {"acao": "apagar"}, "Apaguei a imagem.",
    )
    memoria.gravar(
        "desligue a imagem", "pedido", "", "acoes", "tvbox",
        "Apaguei a imagem.", {"acao": "apagar"},
    )

    item = banco.listar()[0]
    assert item["parametros"]["acao"] == "apagar"
    assert memoria.parecido("desligue a imagem agora")["intent"] == "tvbox"

    memoria.apagar_frase(banco.apagar(item["id"]))

    assert banco.listar() == []
    assert banco.achar("desligue a imagem") is None
    assert memoria.parecido("desligue a imagem agora") is None


def test_o_pedido_da_ponte_fica_no_banco_e_no_bloco(tmp_path, monkeypatch):
    from core.blocos.aprendizagem import Aprendizagem

    def falsa(_comando, **_kwargs):
        return {"intent": "tvbox", "parametros": {"acao": "apagar"}}

    monkeypatch.setattr("core.ponte.pedir_analise", falsa)

    class Cerebro:
        def detectar_intencao(self, _comando):
            return {"intent": "nao_entendi", "parametros": {}}

    banco = Banco(tmp_path)
    memoria = Aprendizagem(tmp_path)
    leitura = ler_frase("desligue")
    vindo = decidir(
        Cerebro(),
        "escreva uma mensagem...desligue",
        leitura,
        memoria,
        lambda: None,
        banco=banco,
    )

    assert vindo["origem"] == "ponte"
    assert vindo["bloco"] == "acoes"
    assert vindo["frase_banco"] == "desligue"
    guardado = banco.achar("desligue")
    assert guardado["intent"] == "tvbox"
    assert guardado["parametros"]["acao"] == "apagar"
    assert guardado["bloco"] == "acoes"
    de_novo = decidir(Cerebro(), "desligue", ler_frase("desligue"), memoria, lambda: None, banco=banco)
    assert de_novo["origem"] == "banco"
    assert de_novo["parametros"]["acao"] == "apagar"
    import sqlite3

    linha = sqlite3.connect(memoria.arquivo).execute(
        "SELECT bloco, intent FROM pensamento"
    ).fetchone()
    assert linha == ("acoes", "tvbox")
