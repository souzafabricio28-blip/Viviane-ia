"""Microfone sempre ligado: ouve "Viviane" ou duas palmas e atende o pedido sem apertar nada."""

from __future__ import annotations

import collections
import logging
import queue
import re
import threading
import time
import unicodedata
from difflib import SequenceMatcher
from typing import Callable

import numpy as np

log = logging.getLogger("Viviane.Escuta")

TAXA = 16000
BLOCO = 480  # 30 ms
SEG_POR_BLOCO = BLOCO / TAXA

# Duas palmas fortes: pico bem alto (TV/clique fraco não conta).
_PALMA_MIN_BLOCOS = 2
_PALMA_MAX_BLOCOS = 5
_PALMA_INTERVALO_MIN = 0.22
_PALMA_INTERVALO_MAX = 0.90
_PALMA_LIMIAR_PISO = 2200.0
_PALMA_COOLDOWN_S = 4.0
_POS_ACORDAR_IGNORA_S = 2.5

# Textos que o Whisper inventa quando só há ruído
_ALUCINACOES = (
    "amara.org", "legendas", "inscreva-se", "obrigado por assistir", "obrigada por assistir",
    "até a próxima", "ate a proxima", "tchau tchau", "música", "musica",
)
_NAO_E_NOME = frozenset({"vivida", "vivido", "vividas", "vividos", "vivios"})
_APELIDOS_CHAMADA = frozenset({"oi", "ei", "ola", "olá", "hey", "ok", "e", "ai", "aí", "opa", "fala"})


class DetectorPalmas:
    """Conta estalos curtos no RMS. Duas palmas próximas acordam a Viviane.

    O tempo é o do áudio (segundos de amostra), não o relógio de parede — assim
    o detector funciona igual no microfone ao vivo e nos testes com fila.
    """

    def __init__(self) -> None:
        self._em_pico = False
        self._blocos_pico = 0
        self._pico_max = 0.0
        self._marcas: list[float] = []
        self._pos_fala = False
        self._t = 0.0
        self._cooldown_ate = 0.0

    def reset(self) -> None:
        self._em_pico = False
        self._blocos_pico = 0
        self._pico_max = 0.0
        self._marcas.clear()
        self._pos_fala = False
        self._t = 0.0

    def alimentar(self, rms: float, ruido: float, agora: float | None = None) -> bool:
        """Devolve True quando detecta a segunda palma válida."""
        if agora is None:
            self._t += SEG_POR_BLOCO
            agora = self._t
        else:
            self._t = agora
        if agora < self._cooldown_ate:
            self._em_pico = False
            self._blocos_pico = 0
            self._marcas.clear()
            return False
        # Palma de verdade: bem mais alta que a TV/ambiente.
        limiar = max(float(ruido) * 14.0, _PALMA_LIMIAR_PISO)
        if rms >= limiar:
            if self._pos_fala:
                return False
            if not self._em_pico:
                self._em_pico = True
                self._blocos_pico = 1
                self._pico_max = rms
            else:
                self._blocos_pico += 1
                self._pico_max = max(self._pico_max, rms)
                if self._blocos_pico > _PALMA_MAX_BLOCOS:
                    # Fala/TV sustentada — não é palma.
                    self._em_pico = False
                    self._blocos_pico = 0
                    self._pico_max = 0.0
                    self._marcas.clear()
                    self._pos_fala = True
            return False

        if self._pos_fala:
            self._pos_fala = False
            self._em_pico = False
            self._blocos_pico = 0
            self._pico_max = 0.0
            return False

        if not self._em_pico:
            self._limpar_velhas(agora)
            return False

        blocos = self._blocos_pico
        pico_rms = self._pico_max
        self._em_pico = False
        self._blocos_pico = 0
        self._pico_max = 0.0
        if blocos < _PALMA_MIN_BLOCOS or blocos > _PALMA_MAX_BLOCOS:
            return False
        if pico_rms < limiar * 1.15:
            return False

        self._limpar_velhas(agora)
        if self._marcas:
            gap = agora - self._marcas[-1]
            if gap < _PALMA_INTERVALO_MIN:
                return False
            if gap <= _PALMA_INTERVALO_MAX:
                self._marcas.clear()
                self._cooldown_ate = agora + _PALMA_COOLDOWN_S
                log.info("Duas palmas detectadas (pico %.0f).", pico_rms)
                return True
        self._marcas = [agora]
        log.info("Palma 1/2 (pico %.0f, %d blocos). Bata de novo.", pico_rms, blocos)
        return False

    def _limpar_velhas(self, agora: float) -> None:
        self._marcas = [t for t in self._marcas if agora - t <= _PALMA_INTERVALO_MAX]


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^\w]", "", s)


def parece_nome(palavra: str, nome: str = "viviane") -> bool:
    p = _norm(palavra)
    if len(p) < 4:
        return False
    if p == nome:
        return True
    if p in _NAO_E_NOME:
        return False
    # O Whisper costuma cortar o nome: "Vivi", "Vivi a", "Vivian", "Viviani"...
    if p.startswith("vivi") and len(p) <= 8 and p not in _NAO_E_NOME:
        return True
    return SequenceMatcher(None, p, nome).ratio() >= 0.74


def extrair_chamada(texto: str, nome: str = "viviane") -> tuple[bool, str]:
    """Procura o nome dela na frase. Devolve (chamou, resto_depois_do_nome).

    'Viviane, que horas são?' -> (True, 'que horas são?')
    'oi Vivi Ane'             -> (True, '')
    """
    palavras = texto.split()
    for i, palavra in enumerate(palavras):
        achou, usadas = False, 1
        junto = _norm(palavra + palavras[i + 1]) if i + 1 < len(palavras) else ""
        if junto and (junto == nome or SequenceMatcher(None, junto, nome).ratio() >= 0.9):
            achou, usadas = True, 2  # "Vivi Ane"
        elif parece_nome(palavra, nome):
            achou = True
        if not achou:
            continue
        resto = " ".join(palavras[i + usadas:]).lstrip(" ,.:;!?-–—")
        return True, resto.strip()
    return False, ""


def ajustar_volume_microfone(percentual: int) -> str:
    """Sobe o nível de entrada do microfone padrão do Windows (nunca abaixa) e tira o mudo.

    Ganho analógico melhora a relação sinal/ruído; amplificar depois, no software, não.
    """
    if percentual <= 0:
        return "ajuste desligado"
    try:
        from ctypes import POINTER, cast

        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

        mic = AudioUtilities.GetMicrophone()
        iface = mic.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        vol = cast(iface, POINTER(IAudioEndpointVolume))
        atual = vol.GetMasterVolumeLevelScalar()
        alvo = min(1.0, percentual / 100)
        if vol.GetMute():
            vol.SetMute(0, None)
        if atual < alvo:
            vol.SetMasterVolumeLevelScalar(alvo, None)
            return f"volume do microfone {atual:.0%} -> {alvo:.0%}"
        return f"volume do microfone já em {atual:.0%}"
    except Exception as exc:
        return f"não consegui ajustar o volume do microfone: {exc}"


_DORMIR = (
    "pode descansar", "para de ouvir", "pare de ouvir", "pode dormir", "pode parar de ouvir",
)


def pede_pra_dormir(texto: str) -> bool:
    t = texto.lower().strip()
    return any(frase in t for frase in _DORMIR)


def pede_standby(texto: str) -> bool:
    """Standby fecha o microfone. Não basta esperar o nome de novo."""
    t = (texto or "").lower()
    t = t.replace("stand by", "standby").replace("estad by", "standby").replace("estande by", "standby")
    if re.search(r"(?<![a-z])standby(?![a-z])", t):
        return True
    # "desligar o microfone" NÃO é desligar a TV.
    if re.search(r"\bmicrofone\b", t) and re.search(
        r"\b(?:deslig\w*|fech\w*|parar|pare|desativ\w*|mute|mudo)\b", t,
    ):
        return True
    if re.search(r"\b(?:desliga|desligar|fecha|fechar)\s+(?:o\s+)?(?:mic|microfone)\b", t):
        return True
    return False


def decidir_escuta(acordada: bool, texto: str, nome: str = "viviane") -> tuple[bool, str]:
    """Uma chamada ou duas palmas armam. Depois ela só espera comando, sem perguntar de novo.

    Devolve (continua_acordada, acao). Ação é 'ignorar', 'armar', 'dormir', 'standby' ou o pedido.
    """
    chamou, resto = extrair_chamada(texto, nome)
    if pede_standby(resto or texto):
        return False, "standby"
    if chamou:
        pedido = resto if len(re.sub(r"[\W_]", "", resto)) >= 3 else ""
        if pedido and pede_pra_dormir(pedido):
            return False, "dormir"
        if pedido:
            return True, pedido
        return True, "armar"
    if not acordada:
        return False, "ignorar"
    if pede_pra_dormir(texto):
        return False, "dormir"
    # quasi_comando sozinho NÃO basta: diálogo da TV com "volume"/"play" passava.
    if parece_pedido(texto) or parece_fala_com_ela(texto):
        return True, texto
    return True, "ignorar"


def interrupcao(texto: str) -> str:
    """Enquanto ela fala, só um 'parar' ou 'standby' curto corta. O resto segue."""
    from core.actions.atalhos import eh_comando_parar

    if pede_standby(texto):
        return "standby"
    if eh_comando_parar(texto):
        return "parar"
    return ""


def quase_comando(texto: str) -> bool:
    """Rascunho torto que ainda parece pedido: 'volubi 40', 'canal vinte'."""
    c = (texto or "").lower().strip()
    if not c or eh_lixo(c) or pede_standby(c):
        return False
    if re.search(r"\bmicrofone\b", c):
        return False
    palavras = c.split()
    if len(palavras) > 8:
        return False
    if re.search(r"\b(?:volu\w*|canal|volume|mute|mudo)\b", c) and len(palavras) <= 6:
        return True
    return re.search(
        r"\b(?:netflix|youtube|you tube|brave|favorit\w*|deslig\w*|"
        r"liga|ligar|ligue|agend\w*|program\w*|lista\w*|horas?|paus\w*|play|"
        r"abre\w*|abri\w*|fecha\w*|cinemax|globo|discovery|standby|stb|"
        r"mute|mutar|silenciar)\b",
        c,
    ) is not None


def parece_pedido(texto: str) -> bool:
    """Pedido de verdade. Conversa e diálogo da TV não entram."""
    if not texto or eh_lixo(texto) or pede_standby(texto):
        return False
    from core.skills.tvbox import interpretar_tvbox

    solto = {"voltar", "ok", "play", "cima", "baixo", "esquerda", "direita", "home", "menu", "conectado"}
    frases = [texto]
    # Só força "na tv" se a frase já parece comando de aparelho — nunca com microfone.
    if quase_comando(texto) and not re.search(r"\bmicrofone\b", texto.lower()):
        frases.append(f"{texto} na tv")
    for frase in frases:
        lido = interpretar_tvbox(frase)
        acao = str((lido or {}).get("parametros", {}).get("acao") or "")
        if not acao or acao in ("status", "conectado"):
            continue
        if acao in solto and len((texto or "").split()) > 6:
            continue
        if acao in ("desligar", "apagar", "reiniciar") and not re.search(
            r"\b(?:tv|tvbox|caixa|rpc|tela|imagem)\b", (texto or "").lower(),
        ):
            continue
        return True
    c = (texto or "").lower()
    if re.search(r"\b(?:que horas|boa noite|bom dia|boa tarde|previs[aã]o|clima|banco)\b", c):
        return True
    from core.skills.voz_dono import pede_cadastrar_voz, pede_sintetizar_voz

    if pede_cadastrar_voz(c) or pede_sintetizar_voz(c):
        return True
    from core.actions.atalhos import eh_comando_parar

    return eh_comando_parar(c)


def rascunho_basta(texto: str) -> bool:
    """Pedido já claro não passa pelo modelo grande. Isso é o que mais atrasa a resposta."""
    return parece_pedido(texto) or parece_fala_com_ela(texto)


def parece_fala_com_ela(texto: str) -> bool:
    """Pergunta curta para a Viviane. Diálogo de filme não entra."""
    c = (texto or "").strip().lower()
    if not c or eh_lixo(c) or len(c.split()) > 14:
        return False
    if re.search(r"\b(?:ouvindo|escutando|me fale|fala sobre|fale sobre|me conta|me diga)\b", c):
        return True
    return "?" in c and re.search(r"\b(?:qual|quem|como|onde|quando|por que|porque)\b", c) is not None


def _compativel(rascunho: str, melhor: str) -> bool:
    """O modelo grande não pode transformar o som da TV num comando que o rascunho não tinha."""
    bruto = (rascunho or "").lower()
    fino = (melhor or "").lower()
    if pede_standby(fino) and not pede_standby(bruto):
        return False
    if "deslig" in fino and "deslig" not in bruto:
        return False
    return quase_comando(bruto) or parece_pedido(bruto)


def eh_lixo(texto: str) -> bool:
    t = (texto or "").strip().lower()
    if len(re.sub(r"[\W_]", "", t)) < 2:
        return True
    palavras = t.split()
    if len(palavras) >= 6:
        mais = max(palavras.count(p) for p in set(palavras))
        if mais / len(palavras) >= 0.45:
            return True  # "o que é o que é..." ou "ele ele ele"
        if len(set(palavras)) / len(palavras) < 0.35:
            return True
    if t.count("que é") >= 3 or t.count("o que") >= 4:
        return True
    # Diálogo típico de filme/novela no microfone aberto.
    if len(palavras) >= 8 and re.search(
        r"\b(?:você me disse|ele não disse|eu não sei|vamos sair|eu vou sentir|"
        r"o que você está|a gente vai|eu tinto que)\b",
        t,
    ):
        return True
    # Assistente da própria TV respondendo no ambiente.
    if re.search(
        r"\b(?:o que deseja|que deseja|fabr[ií]cio|fadrice|fabriz|fabrisse|"
        r"sim,? faz(?:er)? isso|vim,? vim|sim,? fadr)\b",
        t,
    ):
        return True
    return any(a in t for a in _ALUCINACOES)


class EscutaContinua:
    def __init__(
        self,
        *,
        ao_estado: Callable[[str], None],
        ao_chamar: Callable[[], None],
        ao_comando: Callable[[str], None],
        nome: str = "viviane",
        janela_conversa: float = 8.0,
    ) -> None:
        self.ao_estado = ao_estado
        self.ao_chamar = ao_chamar
        self.ao_comando = ao_comando
        self.nome = nome.lower()
        self.janela_conversa = janela_conversa

        self._fila: queue.Queue[np.ndarray] = queue.Queue()
        self._rodando = False
        self._pausado = False
        self._thread: threading.Thread | None = None
        self._ruido = 60.0
        self._acordada = False
        self._acordada_ate = 0.0
        self._palmas = DetectorPalmas()
        self._so_corte_ate = 0.0
        self._ultimo_bloco = time.time()
        self._ultimo_audio: np.ndarray | None = None
        self._cadastrando = False
        self._amostras_voz: list[np.ndarray] = []
        self._cadastro_ate = 0.0
        self._cadastro_min_s = 25.0
        self._cadastro_max_s = 45.0
        self._ignorar_ate = 0.0
        self._stream = None
        self.ultimo_erro = ""

    # ── controle ───────────────────────────────────────────────────────

    @property
    def ligado(self) -> bool:
        return self._rodando and not self._pausado

    def iniciar(self) -> None:
        if self._rodando:
            return
        self._rodando = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="escuta")
        self._thread.start()

    def parar(self) -> None:
        self._rodando = False

    def pausar(self) -> None:
        self._pausado = True
        self._drenar()

    def retomar(self, *, acordada: bool = False) -> None:
        self._drenar()
        if acordada:
            self._armar()
        self._pausado = False

    def _armar(self, motivo: str = "chamada") -> None:
        self._acordada = True
        self._acordada_ate = time.time() + self.janela_conversa
        # Evita eco da própria fala / da TV logo após acordar.
        self._ignorar_ate = time.time() + _POS_ACORDAR_IGNORA_S
        self._so_corte_ate = max(self._so_corte_ate, self._ignorar_ate)
        self._palmas.reset()
        log.info("Acordada (%s). Os próximos pedidos não precisam do nome.", motivo)
        self.ao_estado("acordada")

    def _dormir_janela(self) -> bool:
        """Se a janela de conversa expirou sem pedido, volta a esperar gatilho."""
        if not self._acordada:
            return False
        if time.time() <= self._acordada_ate:
            return False
        self._acordada = False
        self._palmas.reset()
        log.info("Janela de conversa expirou. Esperando Viviane ou duas palmas.")
        self.ao_estado("ouvindo")
        return True

    # ── áudio ──────────────────────────────────────────────────────────

    def _drenar(self) -> None:
        try:
            while True:
                self._fila.get_nowait()
        except queue.Empty:
            pass

    def _limiar(self, falando: bool) -> float:
        # Microfones fracos (Realtek) têm ruído ~10 e fala ~100-400: o piso fixo alto engolia a voz.
        # Enquanto ela fala, o piso continua baixo o bastante para um "parar" entrar.
        base = max(self._ruido * 4.0, 70.0)
        return max(base, 160.0) if falando else base

    def _proximo_enunciado(
        self, *, espera_max: float | None = None, silencio_fim: float = 0.7, max_dur: float = 14.0,
        ouvir_palmas: bool = False,
    ) -> np.ndarray | str | None:
        """Bloqueia até uma frase terminar. 'palmas' se duas palmas acordarem. None se timeout."""
        from core.voice import esta_falando

        inicio_espera = time.time()
        pre: collections.deque[np.ndarray] = collections.deque(maxlen=10)
        voz: list[np.ndarray] = []
        falando = False
        seguidos = 0
        silencio = 0.0

        while self._rodando:
            if self._pausado:
                self._drenar()
                time.sleep(0.05)
                inicio_espera = time.time()
                return None
            try:
                bloco = self._fila.get(timeout=0.1)
            except queue.Empty:
                if not falando and espera_max and time.time() - inicio_espera > espera_max:
                    return None
                continue

            rms = float(np.sqrt(np.mean(bloco.astype(np.float32) ** 2)))
            limiar = self._limiar(esta_falando())

            if not falando:
                if rms < limiar:
                    self._ruido = 0.98 * self._ruido + 0.02 * rms
                if ouvir_palmas and self._palmas.alimentar(rms, self._ruido):
                    return "palmas"
                pre.append(bloco)
                seguidos = seguidos + 1 if rms > limiar else 0
                # Com palmas ativas, só trata como fala se passar de ~180 ms
                # (palma dura ≤120 ms e não pode virar enunciado).
                precisa = 6 if ouvir_palmas else 3
                if seguidos >= precisa:
                    falando = True
                    voz = list(pre)
                    silencio = 0.0
                    if ouvir_palmas:
                        self._palmas.reset()
                elif espera_max and time.time() - inicio_espera > espera_max:
                    return None
                continue

            voz.append(bloco)
            silencio = 0.0 if rms > limiar * 0.7 else silencio + SEG_POR_BLOCO
            duracao = len(voz) * SEG_POR_BLOCO
            if silencio >= silencio_fim or duracao >= max_dur:
                if duracao - silencio < 0.35:  # estalo, tosse: ignora e continua esperando
                    falando, voz, seguidos, silencio = False, [], 0, 0.0
                    pre.clear()
                    continue
                return np.concatenate(voz)
        return None

    def _transcrever(self, audio: np.ndarray, *, preciso: bool = False) -> str:
        """Rápido (detectar o nome) ou preciso (entender o pedido, modelo maior e vocabulário)."""
        from core.settings import settings
        from core.transcricao import transcrever_audio

        try:
            if not preciso:
                # Sem initial_prompt: com ruído o Whisper devolve o próprio prompt como se fosse fala.
                # tiny + beam 1: o ouvido. O modelo small só entra se o rascunho não for um pedido.
                return transcrever_audio(
                    audio, prompt=None, hotwords="Viviane", modelo="tiny", beam_size=1,
                )
            # Em teste com voz ruidosa: small 94% de acerto, base 58%, tiny 75%. Dica de vocabulário não ajudou.
            return transcrever_audio(audio, prompt=None, modelo=settings.whisper_model_comando)
        except Exception as exc:
            log.warning("Falha ao transcrever: %s", exc)
            self.ultimo_erro = str(exc)
            return ""

    # ── laço principal ─────────────────────────────────────────────────

    def _loop(self) -> None:
        import sounddevice as sd

        from core.settings import settings
        log.info("Microfone: %s", ajustar_volume_microfone(settings.mic_volume))

        while self._rodando:
            if self._pausado:
                time.sleep(0.2)
                continue
            try:
                with sd.InputStream(
                    samplerate=TAXA, channels=1, dtype="int16", blocksize=BLOCO,
                    callback=self._ouvir_bloco,
                ) as stream:
                    self._stream = stream
                    self._ultimo_bloco = time.time()
                    log.info("Microfone aberto, escutando por '%s' ou duas palmas", self.nome)
                    self.ao_estado("acordada" if self._acordada else "ouvindo")
                    self._ciclo()
            except Exception as exc:
                self.ultimo_erro = str(exc)
                log.warning("Microfone indisponível: %s", exc)
                self.ao_estado("sem_microfone")
                time.sleep(3)

    def _ouvir_bloco(self, indata, _frames, _tempo, status) -> None:
        self._ultimo_bloco = time.time()
        if status:
            log.warning("Microfone: %s", status)
        self._fila.put(indata[:, 0].copy())

    def _audio_morreu(self) -> bool:
        stream = self._stream
        if stream is not None and not stream.active:
            return True
        return time.time() - self._ultimo_bloco > 4

    def _ciclo(self) -> None:
        from core.voice import esta_falando, parar_fala

        while self._rodando:
            if self._pausado:
                time.sleep(0.1)
                continue

            if not self._cadastrando:
                self._dormir_janela()

            cortando = esta_falando() or time.time() < self._so_corte_ate
            # No cadastro: frases longas e pausas naturais, sem cortar o texto.
            if self._cadastrando and not cortando:
                espera, silencio, max_dur = 2.0, 1.2, 20.0
            elif cortando:
                espera, silencio, max_dur = 0.8, 0.32, 1.6
            else:
                espera, silencio, max_dur = 1.0, 0.4, 8.0
            audio = self._proximo_enunciado(
                espera_max=espera,
                silencio_fim=silencio,
                max_dur=max_dur,
                ouvir_palmas=not self._acordada and not cortando and not self._cadastrando,
            )
            # Não usar `audio == "palmas"`: com ndarray o NumPy estoura
            # "truth value of an array... ambiguous" e derruba o microfone.
            if isinstance(audio, str) and audio == "palmas":
                self._drenar()
                self._armar("duas palmas")
                # Sem "Sim, Fabricio": essa fala acorda a TV e o microfone de novo.
                continue
            if audio is None or not isinstance(audio, np.ndarray):
                if self._audio_morreu():
                    log.warning("O microfone parou de entregar som. Abrindo de novo.")
                    self._drenar()
                    return
                continue

            duracao = len(audio) / TAXA
            if time.time() < self._ignorar_ate and not self._cadastrando:
                continue
            if cortando or esta_falando():
                # A fala dela não pode segurar o "parar" até o silêncio do fim.
                if duracao > 1.8:
                    audio = audio[int(-1.5 * TAXA):]
                texto = self._transcrever(audio)
                corte = interrupcao(texto)
                if corte == "standby":
                    self._entrar_standby()
                    return
                if corte == "parar":
                    log.info("Pare por voz: %r", texto)
                    parar_fala()
                    self._drenar()
                continue

            texto = self._transcrever(audio)
            rms = float(np.sqrt(np.mean(audio.astype(np.float32) ** 2)))
            log.info("Ouvi (%.1fs, ruído %.0f, rms %.0f): %r", duracao, self._ruido, rms, texto)
            self._ultimo_audio = audio
            if not texto or eh_lixo(texto):
                if self._cadastrando and rms >= max(self._ruido * 3.0, 100.0):
                    self._alimentar_cadastro(audio)
                continue
            # Longe do microfone (TV/ambiente): só aceita se for standby/dormir.
            perto = rms >= max(self._ruido * 3.2, 110.0)
            if self._acordada and not perto and not pede_standby(texto) and not pede_pra_dormir(texto):
                log.info("Longe do microfone, ignorei: %r (rms %.0f)", texto, rms)
                continue

            if self._cadastrando:
                from core.skills.voz_dono import pede_finalizar_cadastro_voz

                # No cadastro só "standby" cancela — "desligar o microfone" faz parte do texto.
                if re.search(r"(?<![a-z])standby(?![a-z])", (texto or "").lower()):
                    self._cadastrando = False
                    self._amostras_voz.clear()
                    self._entrar_standby()
                    return
                if pede_finalizar_cadastro_voz(texto):
                    self._finalizar_cadastro_voz()
                    continue
                if perto:
                    self._alimentar_cadastro(audio)
                continue

            estava_acordada = self._acordada
            self._acordada, acao = decidir_escuta(self._acordada, texto, self.nome)
            if acao == "ignorar":
                # Rascunho torto (ex.: "Volubi 40"): só refina se já acordada.
                if estava_acordada and quase_comando(texto) and duracao <= 8:
                    final = self._refinar(audio, texto)
                    if parece_pedido(final) or parece_fala_com_ela(final):
                        self._executar(final)
                    else:
                        log.info("Som da TV, ignorei: %r", texto)
                elif estava_acordada:
                    log.info("Som da TV, ignorei: %r", texto)
                continue
            if acao == "armar":
                self._armar("viviane")
                # Sem resposta falada: evita eco no mic e acordar a TV.
                continue
            if acao == "standby":
                self._entrar_standby()
                return
            if acao == "dormir":
                self._acordada = False
                self._acordada_ate = 0.0
                self._palmas.reset()
                log.info("Voltou a esperar Viviane ou duas palmas.")
                self.ao_estado("ouvindo")
                continue
            if duracao > 8 and not parece_pedido(acao) and not parece_fala_com_ela(acao):
                log.info("Som da TV, ignorei (%.0fs): %r", duracao, texto)
                continue
            if rascunho_basta(acao):
                self._executar(acao)
                continue
            final = self._refinar(audio, acao)
            if not parece_pedido(final) and not parece_fala_com_ela(final):
                if parece_pedido(acao) or parece_fala_com_ela(acao):
                    final = acao
                else:
                    log.info("Som da TV, ignorei: %r", final)
                    continue
            self._executar(final)

    def _refinar(self, audio: np.ndarray, rascunho: str) -> str:
        """Ouve o pedido de novo com o modelo maior; se falhar, fica com o rascunho."""
        self.ao_estado("transcrevendo")
        melhor = self._transcrever(audio, preciso=True)
        log.info("Refinado: %r (rascunho %r)", melhor, rascunho)
        if not melhor or eh_lixo(melhor) or not _compativel(rascunho, melhor):
            return rascunho
        chamou, resto = extrair_chamada(melhor, self.nome)
        if not chamou:
            return melhor
        return resto if len(re.sub(r"[\W_]", "", resto)) >= 3 else rascunho

    def _executar(self, texto: str) -> None:
        from core.skills.voz_dono import mesma_voz, pede_cadastrar_voz, tem_perfil

        self._so_corte_ate = time.time() + 1.0
        if pede_cadastrar_voz(texto):
            self._iniciar_cadastro_voz()
            self.ao_estado("processando")
            try:
                self.ao_comando(texto)
            except Exception as exc:
                log.warning("Falha ao iniciar cadastro de voz: %s", exc)
            self._drenar()
            self._armar("cadastro de voz")
            return

        if tem_perfil() and self._ultimo_audio is not None and not pede_standby(texto):
            ok, score = mesma_voz(self._ultimo_audio)
            if not ok:
                log.info("Comando ignorado: não é a voz cadastrada (score=%.2f).", score)
                self.ao_estado("acordada")
                self._acordada_ate = time.time() + self.janela_conversa
                return

        self.ao_estado("processando")
        try:
            self.ao_comando(texto)
        except Exception as exc:
            log.warning("Falha ao executar comando por voz: %s", exc)
        self._drenar()
        time.sleep(0.3)
        self._drenar()
        self._armar("depois do comando")

    def _iniciar_cadastro_voz(self) -> None:
        self._cadastrando = True
        self._amostras_voz = []
        self._cadastro_ate = time.time() + 180.0
        self._acordada = True
        self._acordada_ate = self._cadastro_ate
        log.info("Cadastro de voz iniciado. Leia o texto; ao terminar diga o comando de gravar.")

    def _alimentar_cadastro(self, audio: np.ndarray) -> None:
        """Só acumula áudio. A gravação no banco acontece no comando de finalizar."""
        if time.time() > self._cadastro_ate:
            self._cadastrando = False
            self._amostras_voz.clear()
            log.warning("Cadastro de voz expirou sem finalizar.")
            try:
                self.ao_comando("__voz_cadastro_falhou__")
            except Exception:
                pass
            return

        self._amostras_voz.append(audio.copy())
        total = sum(len(a) for a in self._amostras_voz) / TAXA
        log.info("Cadastro de voz: %.1fs gravados (aguarde o comando para salvar).", total)
        # Mantém a janela aberta enquanto lê.
        self._acordada_ate = time.time() + 60.0

    def _finalizar_cadastro_voz(self) -> None:
        from core.skills.voz_dono import extrair_perfil, fundir_perfis, gravar_amostra_wav, salvar_perfil

        total = sum(len(a) for a in self._amostras_voz) / TAXA
        if total < 8.0:
            log.warning("Cadastro curto demais (%.1fs). Peça para ler de novo.", total)
            try:
                self.ao_comando("__voz_cadastro_falhou__")
            except Exception:
                pass
            self._cadastrando = False
            self._amostras_voz.clear()
            return

        juntos = np.concatenate(self._amostras_voz)
        pedacos = []
        passo = int(2.0 * TAXA)
        for i in range(0, max(1, len(juntos) - passo), passo // 2):
            pedacos.append(extrair_perfil(juntos[i : i + passo], taxa=TAXA))
        if not pedacos:
            pedacos = [extrair_perfil(juntos, taxa=TAXA)]
        perfil = fundir_perfis(pedacos)
        salvar_perfil(perfil, amostras=len(self._amostras_voz))
        try:
            gravar_amostra_wav(juntos)
        except Exception as exc:
            log.warning("Não gravei wav de auditoria: %s", exc)
        self._cadastrando = False
        self._amostras_voz.clear()
        log.info("Cadastro de voz concluído (%.1fs).", total)
        try:
            self.ao_comando("__voz_cadastrada__")
        except Exception as exc:
            log.warning("Falha ao confirmar cadastro: %s", exc)
        self._armar("voz cadastrada")

    def _entrar_standby(self) -> None:
        """Para a fala e solta o microfone. O laço fecha o InputStream ao sair."""
        from core.voice import parar_fala

        log.info("Standby: microfone fechado.")
        parar_fala()
        self._acordada = False
        self._acordada_ate = 0.0
        self._cadastrando = False
        self._amostras_voz.clear()
        self._palmas.reset()
        self.pausar()
        self.ao_estado("standby")
