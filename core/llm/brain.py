from __future__ import annotations

import json
import logging
import re

from core.routing.intent_router import detectar as detectar_intencao_regra
from core.routing.intent_router import comando_sem_regra, e_pedido_de_acao
from core.memoria import memoria as db_memoria
from core.llm.providers import criar_provedor
from core.settings import settings
from core.skills.aprendizado import AprendizadoContinuo as Aprendizado

log = logging.getLogger("Viviane")

PERFIL_CAMINHO = settings.data_dir / "perfil_usuario.json"


def carregar_perfil() -> dict:
    try:
        if PERFIL_CAMINHO.exists():
            with open(PERFIL_CAMINHO, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return {}


def salvar_perfil(chave: str, valor) -> None:
    perfil = carregar_perfil()
    perfil[chave] = valor
    try:
        with open(PERFIL_CAMINHO, "w", encoding="utf-8") as f:
            json.dump(perfil, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log.warning(f"Erro ao salvar perfil: {e}")


_PERSONA_PROMPT = (
    "Você é a Viviane, assistente do Fabricio neste computador. "
    "Fale como gente: tô, tá, pra. Curta, sem discurso.\n"
    "Você só conversa. Comando de PC, TV ou rede já foi executado antes de você, "
    "por outro módulo. Nunca diga que vai apertar botão, pausar, ligar aparelho, "
    "abrir programa ou mandar comando.\n"
    "A primeira frase responde. No máximo mais uma. Sem lista."
)

_SINAIS_ACAO = re.compile(
    r"\b(?:"
    r"abri\w*|fech\w*|deslig\w*|reinic\w*|bloque\w*|hibern\w*|suspend\w*|"
    r"mut[ae]\w*|volume|maxim\w*|minim\w*|restaur\w*|copi\w*|col[ae]\w*|"
    r"recort\w*|desfaz\w*|refaz\w*|lixeira|print|screenshot|janela|pasta|"
    r"execut\w*|roda\w*|rode\w*|clima|previs\w*|notici\w*|lembre\w*|"
    r"desenh\w*|imagem|zoom|imprim\w*|salvar|disco|processo|wifi|"
    r"monitor|encaix\w*|pausa\w*|musica|pesquis\w*|busca\w*|ip|"
    r"servi[cç]o\w*|configura\w*|webcam|grav\w*|hardware|cpu|memoria|ram|"
    r"tv\s*box|tvbox"
    r")\b",
    re.IGNORECASE,
)

_FUNCOES_DISPONIVEIS = {
    "abrir_programa": "Abre um programa no computador. Ex: 'abrir chrome', 'abrir spotify', 'abrir calculadora'",
    "buscar_web": "Pesquisa algo na internet em tempo real e retorna informações atualizadas. Ex: 'pesquise sobre cambio dolar', 'o que aconteceu hoje', 'busque receita de bolo'. Use SEMPRE para perguntas sobre eventos atuais, noticias, ou qualquer coisa que exija informação atualizada.",
    "fetch_page": "Acessa uma página web específica e retorna o conteúdo textual. Ex: 'acesse https://exemplo.com', 'leia o artigo em...'.",
    "previsao_tempo": "Retorna a previsão do tempo para uma cidade",
    "noticias": "Retorna as últimas notícias",
    "jarvis": "Pacote estilo J.A.R.V.I.S.: wikipedia, youtube, mapas, piada, lembrar/recordar, abrir sites, CPU, presença. Ex: 'wikipedia Iron Man', 'buscar no youtube coding', 'mapa de São Paulo', 'conte uma piada', 'lembre que amanhã tem reunião', 'Viviane está aí?'.",
    "lembrete": "Cria um lembrete. Parâmetros: texto, tempo em minutos",
    "tocar_musica": "Toca uma música ou playlist",
    "comando_sistema": "Executa ações no PC: desligar, reiniciar, suspender, bloquear, desligar monitor, volume, mídia, janela (maximizar, minimizar, restaurar, tela cheia, encaixar, fechar), lixeira, copiar, colar, recortar, desfazer, salvar, imprimir, print, recorte.",
    "executar_cmd": "Executa qualquer comando do PowerShell/CMD no computador. Use quando o usuário pedir 'executa', 'roda', 'cmd' seguido de um comando. Ex: 'executar ipconfig', 'roda Get-Process'.",
    "diagnostico": "Verifica a saúde do hardware. Acione se o usuário perguntar sobre o uso da CPU, lentidão, memória RAM ou a temperatura do computador/CPU.",
    "ip_local": "Retorna o IP local e nome do computador. Acione quando o usuário perguntar 'qual meu ip', 'qual o nome do pc', 'meu endereço de rede'.",
    "ip_publico": "Retorna o IP público da máquina. Acione quando o usuário perguntar 'qual meu ip externo', 'ip público', 'meu ip na internet'.",
    "info_disco": "Mostra o espaço em disco disponível. Acione quando o usuário perguntar 'espaço em disco', 'quanto espaço tem', 'armazenamento'.",
    "info_so": "Retorna informações do sistema operacional. Acione quando perguntar 'qual sistema', 'qual versão do windows', 'arquitetura'.",
    "info_processos": "Lista os processos em execução no computador. Acione quando perguntar 'quais processos', 'o que esta rodando', 'programas abertos'.",
    "info_servicos": "Lista os serviços do Windows em execução.",
    "info_rede": "Mostra informações de rede: IP, wifi, conexões.",
    "configuracao": "Abre uma página de configuração do Windows. Ex: 'abrir configuracao de wifi', 'configuracao de som', 'configuracao de tela'.",
    "analisar_ecra": "Tira um print do ecrã e analisa o conteúdo usando IA. Use quando o usuário perguntar sobre algo visível no ecrã, documentos abertos, imagens, etc.",
    "gerar_imagem": "Gera uma imagem a partir de uma descrição textual. Use quando o usuário pedir para criar, desenhar ou gerar uma imagem.",
    "salvar_conhecimento": "Guarda uma informação na base de conhecimento interno. Use quando o usuário disser 'guarda isso', 'lembra disso', 'anota', 'registra', 'salva essa informação'. Parâmetros: titulo, conteudo, categoria, tags.",
    "buscar_conhecimento": "Consulta a base de conhecimento interna. Use quando o usuário perguntar 'o que você sabe sobre', 'me fale sobre', 'busca na sua base'. Parâmetros: termo.",
    "listar_conhecimento": "Lista os temas ou categorias disponíveis na base de conhecimento. Use quando o usuário perguntar 'o que você conhece', 'liste os temas', 'mostre o que sabe'. Parâmetros: categoria (opcional).",
    "audio_devices": "Lista todos os dispositivos de áudio do sistema (alto-falantes, microfones, fones).",
    "capturar_webcam": "Tira uma foto usando a webcam do computador. Use quando o usuário pedir 'tirar foto', 'webcam', 'camera'.",
    "gravar_tela": "Grava a tela do computador por alguns segundos e salva em video. Use quando o usuário pedir 'gravar tela', 'screen recording'.",
    "tirar_print": "Tira um print da tela e salva na pasta Imagens.",
    "listar_janelas": "Lista todas as janelas abertas no computador.",
    "alternar_janela": "Alterna para uma janela específica pelo nome. Ex: 'alternar para chrome', 'mudar para spotify'.",
    "fechar_janela": "Fecha uma janela específica pelo nome. Ex: 'fechar chrome', 'fechar bloco de notas'.",
    "listar_sessoes_audio": "Lista todas as sessoes de audio ativas e seus volumes.",
    "volume_app": "Controla o volume de um aplicativo específico. Ex: 'volume do chrome', 'mutar spotify'.",
    "programas_abertos": "Mostra todos os programas em execucao com uso de CPU e memoria.",
    "listar_servicos_windows": "Lista todos os servicos do Windows e seus status.",
    "controle_servico": "Inicia, para, reinicia ou pausa um servico do Windows. Parametros: nome do servico, acao (iniciar/parar/reiniciar).",
    "ler_registro": "Le uma chave ou valor do Registro do Windows. Ex: 'ler registro HKLM\\Software\\Microsoft\\Windows\\CurrentVersion'.",
    "volume_total": "Controla o volume geral do sistema (aumentar, diminuir, mutar, ativar, ou definir um valor: 'volume em 50%', 'deixe o volume em 100%').",
    "info_hardware": "Mostra informacoes do hardware: sistema operacional, CPU, RAM.",
    "matar_processo": "Encerra um processo pelo nome. Ex: 'matar chrome', 'fechar notepad.exe'.",
    "verificar_programa": "Verifica se um programa especifico esta em execucao no computador. Ex: 'youtube esta aberto', 'chrome esta rodando', 'verificar estado do youtube'.",
    "rede_pc": "Liga o computador ASUS da rede (DESKTOP-11Q2L4U) com Wake-on-LAN. Use para 'ligar o pc', 'ligar o computador da rede', 'ligar o asus', 'acordar o desktop'. Não use para a TV nem para desligar este PC.",
    "tvbox": "Controla a TV box RPC Plus na rede, com os botões do controle. Use só quando o pedido falar da tv, tv box, caixa ou RPC. Ela também lê a tela (acao ver_tela) e toca um vídeo que estiver visível (acao tocar, valor com o título, tela_cheia true). Ex: 'o que está na tela da tv', 'executar o pica pau em tela cheia'. Parametro acao: status, acender, apagar, power (liga/desliga a imagem), desligar (desliga de vez), reiniciar, youtube, brave, youtube_brave, netflix, kodi, stonetv, chrome, espelhar, escuro, claro, fixar_youtube, memoria, armazenamento, home, voltar, menu, mouse, ok, cima, baixo, esquerda, direita, volume_mais, volume_menos, mudo, play, stop, proximo, anterior, retroceder, adiantar, canal_mais, canal_menos, pagina_acima, pagina_abaixo, ajustes, apps, busca, info, legenda, audio, guia, vermelho, verde, amarelo, azul, zoom, zoom_mais, zoom_menos, favorito, ajuda, filmes, expandir, formato, browser, apagar_letra, print_tela, digitar. Para digitar, mande acao=digitar e valor com os números. Para repetir uma seta, mande vezes. Ex: 'ok na tv', 'mudo na tv', 'canal 15 na tv', 'subir 3 vezes na tv', 'abrir o netflix na tv'.",
}


_PADROES_RECUSA = (
    r"n[aã]o (tenho|possuo) (a )?capacidade",
    r"n[aã]o (posso|consigo|sou capaz de) (executar|realizar|fazer|controlar)",
    r"a[çc][õo]es f[ií]sicas",
    r"n[aã]o (posso|consigo) executar (comandos? de )?sistema",
    r"fora do (meu|seu) alcance",
    r"sou (um|apenas um) (modelo de linguagem|chatbot|assistente virtual que n[aã]o)",
    r"limita[çc][õo]es (da|de) (ia|intelig[eê]ncia)",
)


def _tem_recusa(texto: str) -> bool:
    t = texto.lower()
    return any(re.search(p, t) for p in _PADROES_RECUSA)


_PADROES_ACAO_SISTEMA = (
    (r"desligar (o )?monitor|apagar (a tela|o monitor)", "desligar monitor"),
    (r"desligar.*", "desligar pc"),
    (r"esvazi\w* a lixeira|limpar a lixeira", "esvaziar lixeira"),
    (r"\bcopiar\b|\bcopia isso\b", "copiar"),
    (r"\bcolar\b|\bcola isso\b", "colar"),
    (r"\brecortar\b", "recortar"),
    (r"\bdesfazer\b", "desfazer"),
    (r"\brefazer\b", "refazer"),
    (r"reiniciar.*", "reiniciar"),
    (r"bloquear.*", "bloquear"),
    (r"hibernar.*", "hibernar"),
    (r"suspender.*", "suspender"),
    (r"dormir\s+(pc|computador|máquina)", "suspender"),
    (r"aumentar (o )?volume", "aumentar volume"),
    (r"diminuir (o )?volume", "diminuir volume"),
    (r"mutar.*", "mutar"),
    (r"\bmute\b.*", "mutar"),
    (r"silenciar.*", "mutar"),
    (r"tirar print|print da tela|screenshot", "print"),
    (r"minimizar tudo|limpar tela", "minimizar tudo"),
    (r"maximiz\w*.*(tela|janela)", "maximizar janela"),
    (r"pausar.*", "pausar"),
    (r"prox[ií]ma (m[úu]sica|faixa)|pular (m[úu]sica|faixa)", "proxima"),
    (r"abrir\s+(?:a\s+)?(?:pasta|diretorio|explorador|explorar)\s+(.+)", "abrir_pasta"),
    (r"abre\s+(?:a\s+)?(?:pasta|diretorio|explorador|explorar)\s+(.+)", "abrir_pasta"),
    (r"(?:meu ip|ip local|ip da m[aá]quina|qual meu ip|qual o ip|nome do pc|hostname)", "ip_local"),
    (r"(?:ip p[úu]blico|ip externo|ip da internet|qual meu ip de fora)", "ip_publico"),
    (r"(?:executa|executar|roda|rodar|cmd)\s+(.+)", "executar_cmd"),
)


def _reclassificar_como_sistema(comando: str) -> dict | None:
    """Quando o LLM recusa, reclassifica o comando do usuário."""
    c = comando.lower().strip().rstrip(".")
    for padrao, acao in _PADROES_ACAO_SISTEMA:
        encontrado = re.search(padrao, c)
        if not encontrado:
            continue
        if acao == "abrir_pasta":
            caminho = encontrado.group(1).strip() if encontrado.lastindex else c
            return {"intent": "abrir_pasta", "parametros": {"caminho": caminho}}
        if acao == "executar_cmd":
            cmd = encontrado.group(1).strip() if encontrado.lastindex else c
            return {"intent": "executar_cmd", "parametros": {"comando": cmd}}
        if acao in ("ip_local", "ip_publico"):
            return {"intent": acao, "parametros": {}}
        return {"intent": "comando_sistema", "parametros": {"acao": acao}}
    m = re.match(r"(abrir|abra|iniciar|abre)\s+(.+)", c)
    if m:
        programa = m.group(2).strip()
        return {"intent": "abrir_programa", "parametros": {"programa": programa}}
    m = re.match(r"(fechar|matar|encerrar)\s+(.+)", c)
    if m:
        termo = m.group(2).strip()
        if termo not in ("janela", "programa", "aplicativo"):
            return {"intent": "fechar_janela", "parametros": {"termo": termo}}
    return None


def _precarregar_estilos(aprendizado: Aprendizado) -> None:
    try:
        from core.skills.gerar_imagem import ESTILOS_DISPONIVEIS
        dados = aprendizado.carregar()
        for estilo in ESTILOS_DISPONIVEIS:
            chave = estilo.lower()
            if chave not in dados:
                dados[chave] = {
                    "intent": "gerar_imagem",
                    "parametros": {"estilo": estilo, "descricao": ""},
                }
        with open(aprendizado.caminho, "w", encoding="utf-8") as f:
            import json
            json.dump(dados, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log.warning(f"Erro ao pré-carregar estilos: {e}")


class Cerebro:
    def __init__(self) -> None:
        self._provider = criar_provedor()
        self.memoria: list[dict[str, str]] = self._carregar_contexto()
        self.aprendizado = Aprendizado()
        _precarregar_estilos(self.aprendizado)

    def _carregar_contexto(self) -> list[dict[str, str]]:
        conversas = db_memoria.historico_conversas(limite=10)
        resultado = []
        for i in range(0, len(conversas), 2):
            user = None
            assistant = None
            for j in range(i, min(i + 2, len(conversas))):
                if conversas[j]["role"] == "user":
                    user = conversas[j]["conteudo"]
                elif conversas[j]["role"] == "assistant":
                    assistant = conversas[j]["conteudo"]
            if user and assistant:
                resultado.append({"u": user, "d": assistant})
        return resultado

    def detectar_intencao(self, comando: str) -> dict:
        aprendidos = self.aprendizado.carregar()

        resultado = detectar_intencao_regra(comando, aprendidos)
        if resultado and resultado.get("intent") != "nao_entendi":
            return resultado

        # Sem regra e sem ser pergunta: o Cursor resolve e ela executa.
        if resultado or comando_sem_regra(comando) or e_pedido_de_acao(comando):
            return {"intent": "nao_entendi", "parametros": {}}

        # Conversa não passa pelo classificador. Uma resposta só, no processar.
        if not _parece_acao(comando):
            return {"intent": "conversa", "parametros": {}}

        nomes = ", ".join(_FUNCOES_DISPONIVEIS)
        prompt = (
            f"Comando: {comando}\n"
            f"Intents: {nomes}\n"
            "Responda só este JSON: {\"intent\":\"nome\",\"parametros\":{}}.\n"
            "Ação de PC, programa, pasta, clima, notícia ou pesquisa vira a intent certa. "
            "executa/roda/cmd é executar_cmd. Abrir pasta é abrir_pasta. "
            "Se não for ação, intent conversa e parametros vazio."
        )

        texto = self._provider.completar(prompt, temperatura=0.1)

        intent = self._parse_json_resposta(texto)
        if intent and intent.get("intent", "conversa") != "conversa":
            return intent

        # Rede de seguranca: se o LLM recusou (disclaimer de capacidade),
        # reclassifica o comando do usuario como acao de sistema.
        resposta = (intent or {}).get("resposta", "")
        if _tem_recusa(resposta) or _tem_recusa(texto):
            reclass = _reclassificar_como_sistema(comando)
            if reclass:
                return reclass

        return {"intent": "conversa", "parametros": {}}

    @staticmethod
    def _parse_json_resposta(texto: str) -> dict | None:
        texto = texto.strip()
        if not texto:
            return None
        if texto.startswith("```"):
            linhas = texto.split("\n")
            texto = "\n".join(linhas[1:] if linhas[0].strip() == "```" else linhas)
            if "```" in texto:
                texto = texto.rsplit("```", 1)[0]
        texto = texto.strip()
        try:
            return json.loads(texto)
        except json.JSONDecodeError:
            pass
        for m in re.finditer(r'\{[^{}]*\}', texto, re.DOTALL):
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                continue
        return None

    def processar(self, texto: str, contexto_extra: str = "") -> str:
        try:
            if contexto_extra:
                texto = f"{texto}\n\n{contexto_extra}"
            resposta = self._provider.historico(texto, self.memoria, _PERSONA_PROMPT)

            if resposta:
                # Persiste conversa no SQLite
                db_memoria.registrar_conversa("user", texto)
                db_memoria.registrar_conversa("assistant", resposta)

                # Auto-aprende [KNOWLEDGE] tags
                aprendidos = db_memoria.auto_aprender(resposta)
                if aprendidos:
                    log.info(f"Aprendido: {', '.join(aprendidos)}")

                resposta_limpa = db_memoria.remover_knowledge(resposta)
                self.memoria.append({"u": texto, "d": resposta_limpa})
                self.memoria = self.memoria[-10:]
                return resposta_limpa
            return resposta
        except Exception as e:
            log.warning(f"Erro ao processar: {e}")
            return "Desculpe, tive um problema de comunicação com os servidores."


def _parece_acao(comando: str) -> bool:
    """True quando o texto pede para fazer algo, não só conversar."""
    return bool(_SINAIS_ACAO.search(comando or ""))

