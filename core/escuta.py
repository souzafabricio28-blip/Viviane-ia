"""Microfone sempre ligado: ouve, espera ouvir "Viviane" e atende o pedido sem apertar nada."""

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

# Textos que o Whisper inventa quando só há ruído
_ALUCINACOES = (
    "amara.org", "legendas", "inscreva-se", "obrigado por assistir", "obrigada por assistir",
    "até a próxima", "ate a proxima", "tchau tchau", "música", "musica",
)
_NAO_E_NOME = frozenset({"vivida", "vivido", "vividas", "vividos", "vivios"})
_APELIDOS_CHAMADA = frozenset({"oi", "ei", "ola", "olá", "hey", "ok", "e", "ai", "aí", "opa", "fala"})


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
    return re.search(r"(?<![a-z])standby(?![a-z])", t) is not None


def decidir_escuta(acordada: bool, texto: str, nome: str = "viviane") -> tuple[bool, str]:
    """Uma chamada arma. Depois ela só espera comando, sem perguntar de novo.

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
    return True, texto


def eh_lixo(texto: str) -> bool:
    t = (texto or "").strip().lower()
    if len(re.sub(r"[\W_]", "", t)) < 2:
        return True
    palavras = t.split()
    if len(palavras) >= 8 and len(set(palavras)) / len(palavras) < 0.35:
        return True  # "ele ele ele ele...": o Whisper travou em repetição
    return any(a in t for a in _ALUCINACOES)


class EscutaContinua:
    def __init__(
        self,
        *,
        ao_estado: Callable[[str], None],
        ao_chamar: Callable[[], None],
        ao_comando: Callable[[str], None],
        nome: str = "viviane",
        janela_conversa: float = 7.0,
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
            self._acordada = True
        self._pausado = False

    # ── áudio ──────────────────────────────────────────────────────────

    def _drenar(self) -> None:
        try:
            while True:
                self._fila.get_nowait()
        except queue.Empty:
            pass

    def _limiar(self, falando: bool) -> float:
        # Microfones fracos (Realtek) têm ruído ~10 e fala ~100-400: o piso fixo alto engolia a voz.
        base = max(self._ruido * 4.0, 70.0)
        return max(base, 400.0) if falando else base

    def _proximo_enunciado(
        self, *, espera_max: float | None = None, silencio_fim: float = 0.7, max_dur: float = 14.0,
    ) -> np.ndarray | None:
        """Bloqueia até uma frase terminar. None se esperou demais ou foi pausada."""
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
                pre.append(bloco)
                seguidos = seguidos + 1 if rms > limiar else 0
                if seguidos >= 3:
                    falando = True
                    voz = list(pre)
                    silencio = 0.0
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
                return transcrever_audio(audio, prompt=None, hotwords="Viviane")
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
                    callback=lambda indata, *_: self._fila.put(indata[:, 0].copy()),
                ):
                    log.info("Microfone aberto, escutando por '%s'", self.nome)
                    self.ao_estado("acordada" if self._acordada else "ouvindo")
                    self._ciclo()
            except Exception as exc:
                self.ultimo_erro = str(exc)
                log.warning("Microfone indisponível: %s", exc)
                self.ao_estado("sem_microfone")
                time.sleep(3)

    def _ciclo(self) -> None:
        from core.actions.atalhos import eh_comando_parar
        from core.voice import esta_falando, parar_fala

        while self._rodando:
            if self._pausado:
                time.sleep(0.1)
                continue

            falando = esta_falando()
            audio = self._proximo_enunciado(espera_max=1.0)
            if audio is None:
                continue

            duracao = len(audio) / TAXA
            if falando or esta_falando():
                # É provavelmente a própria voz dela; só interessa um "pare" ou "standby" curtinho.
                if duracao > 2.5:
                    continue
                texto = self._transcrever(audio)
                if texto and pede_standby(texto):
                    self._entrar_standby()
                    return
                if texto and eh_comando_parar(texto):
                    log.info("Pare por voz: %r", texto)
                    parar_fala()
                continue

            texto = self._transcrever(audio)
            log.info("Ouvi (%.1fs, ruído %.0f): %r", duracao, self._ruido, texto)
            if not texto or eh_lixo(texto):
                continue

            self._acordada, acao = decidir_escuta(self._acordada, texto, self.nome)
            if acao == "ignorar":
                continue
            if acao == "armar":
                log.info("Acordada. Os próximos pedidos não precisam do nome.")
                self.ao_estado("acordada")
                continue
            if acao == "standby":
                self._entrar_standby()
                return
            if acao == "dormir":
                log.info("Voltou a esperar o nome.")
                self.ao_estado("ouvindo")
                continue
            self._executar(self._refinar(audio, acao))

    def _refinar(self, audio: np.ndarray, rascunho: str) -> str:
        """Ouve o pedido de novo com o modelo maior; se falhar, fica com o rascunho."""
        self.ao_estado("transcrevendo")
        melhor = self._transcrever(audio, preciso=True)
        log.info("Refinado: %r (rascunho %r)", melhor, rascunho)
        if not melhor or eh_lixo(melhor):
            return rascunho
        chamou, resto = extrair_chamada(melhor, self.nome)
        if not chamou:
            return melhor
        return resto if len(re.sub(r"[\W_]", "", resto)) >= 3 else rascunho

    def _executar(self, texto: str) -> None:
        self.ao_estado("processando")
        try:
            self.ao_comando(texto)
        except Exception as exc:
            log.warning("Falha ao executar comando por voz: %s", exc)
        self._drenar()
        time.sleep(0.3)
        self._drenar()
        self._acordada = True
        self.ao_estado("acordada")

    def _entrar_standby(self) -> None:
        """Para a fala e solta o microfone. O laço fecha o InputStream ao sair."""
        from core.voice import parar_fala

        log.info("Standby: microfone fechado.")
        parar_fala()
        self._acordada = False
        self.pausar()
        self.ao_estado("standby")
