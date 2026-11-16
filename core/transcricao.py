from __future__ import annotations

import io
import os
import threading
import wave

import numpy as np
from faster_whisper import WhisperModel

from core.settings import settings

_modelos: dict[str, WhisperModel] = {}
_lock = threading.Lock()

def _get_model(nome: str | None = None) -> WhisperModel:
    nome = nome or settings.whisper_model
    with _lock:
        if nome not in _modelos:
            cache_dir = settings.data_dir / "hf_cache"
            cache_dir.mkdir(parents=True, exist_ok=True)
            os.environ.setdefault("HF_HOME", str(cache_dir))
            os.environ.setdefault("XDG_CACHE_HOME", str(cache_dir))
            _modelos[nome] = WhisperModel(nome, device="cpu", compute_type="int8")
        return _modelos[nome]


def pre_carregar(*nomes: str) -> None:
    """Carrega os modelos de voz antes do primeiro uso (evita travar a primeira frase)."""
    for nome in nomes or (None,):
        _get_model(nome)


def _filtrar_graves(audio: np.ndarray, corte: float = 90.0, taxa: int = 16000) -> np.ndarray:
    """Tira ronco e zumbido abaixo da voz; ajuda muito em microfone de notebook."""
    try:
        from scipy.signal import butter, sosfilt
        sos = butter(4, corte, btype="highpass", fs=taxa, output="sos")
        return sosfilt(sos, audio).astype(np.float32)
    except Exception:
        return audio


def preparar_audio(audio_int16: np.ndarray) -> np.ndarray | None:
    """int16 -> float32 filtrado e normalizado. None se for silêncio."""
    audio = audio_int16.astype(np.float32) / 32768.0
    if not audio.size:
        return None
    audio = _filtrar_graves(audio)
    pico = float(np.max(np.abs(audio)))
    if pico < 1e-4:
        return None
    # Microfone baixo: normaliza (limitando o ganho para não amplificar ruído de fundo demais)
    return audio * min(40.0, 0.7 / pico)


def transcrever_audio(
    audio_int16: np.ndarray,
    prompt: str | None = "Viviane",
    *,
    modelo: str | None = None,
    hotwords: str | None = None,
    beam_size: int = 2,
) -> str:
    """Transcreve um trecho de fala já recortado (PCM 16 kHz mono int16)."""
    audio = preparar_audio(audio_int16)
    if audio is None:
        return ""

    segments, _ = _get_model(modelo).transcribe(
        audio,
        language="pt",
        beam_size=beam_size,
        temperature=0.0,
        vad_filter=False,
        condition_on_previous_text=False,
        no_speech_threshold=0.6,
        initial_prompt=prompt,
        hotwords=hotwords,
    )
    return " ".join(seg.text for seg in segments).strip()


def transcrever_wav(wav_bytes: bytes) -> str:
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        frames = wf.readframes(wf.getnframes())
        audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0

    segments, _ = _get_model().transcribe(
        audio,
        language="pt",
        beam_size=1,
        temperature=0.0,
        vad_filter=False,
        condition_on_previous_text=False,
        initial_prompt="oi viviane",
    )
    return " ".join(seg.text for seg in segments).strip()
