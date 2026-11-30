"""Cadastro e reconhecimento da voz do dono (impressão vocal leve em SQLite)."""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
from pathlib import Path

import numpy as np

from core.settings import settings

log = logging.getLogger("Viviane.VozDono")

_lock = threading.Lock()

# Texto para ler em voz alta (~25–35 s). Tem vogais, consoantes e ritmo variados.
# NÃO inclui o comando de finalizar — depois de ler, diga: "pode gravar e guardar a minha voz no banco".
TEXTO_CADASTRO = (
    "Olá Viviane. Eu sou o dono desta casa e estou cadastrando a minha voz agora. "
    "Quero que você reconheça somente a minha fala nos comandos. "
    "Vou contar até dez: um, dois, três, quatro, cinco, seis, sete, oito, nove, dez. "
    "Canal, volume, mudo, ligar a tela, baixar o som. "
    "Hoje o tempo está bom em Jandira e eu mando na televisão e no computador."
)

COMANDO_FINALIZAR = "pode gravar e guardar a minha voz no banco"

_N_MFCC = 13
_N_BANDAS = 26
_LIMIAR_PADRAO = 0.62  # após síntese o perfil fica mais robusto; limiar um pouco mais flexível


def _db() -> Path:
    return settings.data_dir / "voz_dono.db"


def _wav_cadastro() -> Path:
    return settings.data_dir / "voz" / "dono_cadastro.wav"


def _conectar() -> sqlite3.Connection:
    caminho = _db()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(caminho))
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS perfis (
            nome TEXT PRIMARY KEY,
            vetor TEXT NOT NULL,
            amostras INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    return conn


def pede_cadastrar_voz(texto: str) -> bool:
    t = (texto or "").lower()
    if pede_finalizar_cadastro_voz(t) or pede_sintetizar_voz(t):
        return False
    return bool(
        re.search(
            r"\b(?:cadastr\w*|registrar)\b.*\b(?:minha\s+)?voz\b"
            r"|\bvoz\b.*\b(?:cadastr\w*|registrar)\b"
            r"|\benrolar\s+(?:a\s+)?voz\b"
            r"|\btreinar\s+(?:a\s+)?voz\b"
            r"|\bgravar\s+(?:a\s+)?(?:minha\s+)?voz\b",
            t,
        )
    )


def pede_sintetizar_voz(texto: str) -> bool:
    """'sintetizar minha voz' / 'melhorar reconhecimento' a partir da gravação."""
    t = (texto or "").lower()
    return bool(
        re.search(
            r"\b(?:sintetiz\w*|ampliar|fortalec\w*|melhor\w*)\b.*\b(?:voz|reconhec)"
            r"|\bvoz\b.*\b(?:sintetiz\w*|sintese|síntese)\b"
            r"|\bmelhor\w*\s+reconhec"
            r"|\bgerar\w*\s+(?:variacoes|variações|amostras).*\bvoz\b",
            t,
        )
    )


def pede_finalizar_cadastro_voz(texto: str) -> bool:
    """Depois de ler o texto: 'pode gravar e guardar a minha voz no banco'."""
    t = (texto or "").lower()
    if re.search(r"\b(?:pode\s+)?gravar\b.*\b(?:guardar|salvar)\b.*\bvoz\b", t):
        return True
    if re.search(r"\bguardar\b.*\b(?:minha\s+)?voz\b.*\bbanco\b", t):
        return True
    if re.search(r"\b(?:terminei|pronto|finalizei)\b.*\bvoz\b", t):
        return True
    if re.search(r"\b(?:pode\s+)?gravar\b.*\bbanco\b", t):
        return True
    return t.strip() in {
        "pode gravar",
        "pode gravar agora",
        "guardar a voz",
        "guardar no banco",
        "terminei",
        "pronto pode gravar",
    }


def _pre_enfase(sinal: np.ndarray, coef: float = 0.97) -> np.ndarray:
    out = np.empty_like(sinal, dtype=np.float64)
    out[0] = sinal[0]
    out[1:] = sinal[1:] - coef * sinal[:-1]
    return out


def _mel_filtros(n_fft: int, taxa: int, n_bandas: int = _N_BANDAS) -> np.ndarray:
    def hz_mel(hz: float) -> float:
        return 2595.0 * np.log10(1.0 + hz / 700.0)

    def mel_hz(mel: float) -> float:
        return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)

    baixo, alto = hz_mel(0.0), hz_mel(taxa / 2.0)
    pontos = np.linspace(baixo, alto, n_bandas + 2)
    bins = np.floor((n_fft + 1) * mel_hz(pontos) / taxa).astype(int)
    filtros = np.zeros((n_bandas, n_fft // 2 + 1), dtype=np.float64)
    for i in range(n_bandas):
        esq, centro, dir_ = bins[i], bins[i + 1], bins[i + 2]
        if centro == esq:
            centro += 1
        if dir_ == centro:
            dir_ += 1
        for j in range(esq, centro):
            if 0 <= j < filtros.shape[1] and centro != esq:
                filtros[i, j] = (j - esq) / (centro - esq)
        for j in range(centro, dir_):
            if 0 <= j < filtros.shape[1] and dir_ != centro:
                filtros[i, j] = (dir_ - j) / (dir_ - centro)
    return filtros


def extrair_perfil(audio: np.ndarray, taxa: int = 16000) -> np.ndarray:
    """Vetor compacto da voz (MFCC médio + desvio)."""
    if audio is None or len(audio) < taxa // 4:
        return np.zeros(_N_MFCC * 2, dtype=np.float64)
    sinal = audio.astype(np.float64)
    if np.max(np.abs(sinal)) > 1.0:
        sinal = sinal / 32768.0
    sinal = _pre_enfase(sinal)
    quadro = int(0.025 * taxa)
    passo = int(0.010 * taxa)
    if len(sinal) < quadro:
        return np.zeros(_N_MFCC * 2, dtype=np.float64)
    janela = np.hamming(quadro)
    n_fft = 512
    filtros = _mel_filtros(n_fft, taxa)
    mfccs: list[np.ndarray] = []
    for ini in range(0, len(sinal) - quadro, passo):
        pedaco = sinal[ini : ini + quadro] * janela
        espectro = np.abs(np.fft.rfft(pedaco, n=n_fft)) ** 2
        energia = filtros @ espectro
        energia = np.maximum(energia, 1e-10)
        log_mel = np.log(energia)
        # DCT tipo II simples
        n = len(log_mel)
        mfcc = np.zeros(_N_MFCC, dtype=np.float64)
        for k in range(_N_MFCC):
            mfcc[k] = np.sum(log_mel * np.cos(np.pi * k * (np.arange(n) + 0.5) / n))
        mfccs.append(mfcc)
    if not mfccs:
        return np.zeros(_N_MFCC * 2, dtype=np.float64)
    mat = np.stack(mfccs, axis=0)
    vetor = np.concatenate([mat.mean(axis=0), mat.std(axis=0)])
    norma = np.linalg.norm(vetor)
    if norma > 1e-9:
        vetor = vetor / norma
    return vetor


def _similaridade(a: np.ndarray, b: np.ndarray) -> float:
    if a.size == 0 or b.size == 0:
        return 0.0
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na < 1e-9 or nb < 1e-9:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


def tem_perfil(nome: str = "dono") -> bool:
    with _lock:
        with _conectar() as conn:
            row = conn.execute("SELECT 1 FROM perfis WHERE nome = ?", (nome,)).fetchone()
    return row is not None


def carregar_perfil(nome: str = "dono") -> np.ndarray | None:
    with _lock:
        with _conectar() as conn:
            row = conn.execute("SELECT vetor FROM perfis WHERE nome = ?", (nome,)).fetchone()
    if not row:
        return None
    try:
        return np.asarray(json.loads(row[0]), dtype=np.float64)
    except (TypeError, ValueError, json.JSONDecodeError):
        return None


def salvar_perfil(vetor: np.ndarray, *, nome: str = "dono", amostras: int = 1) -> None:
    payload = json.dumps([float(x) for x in vetor.tolist()])
    with _lock:
        with _conectar() as conn:
            conn.execute(
                """
                INSERT INTO perfis (nome, vetor, amostras, updated_at)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(nome) DO UPDATE SET
                    vetor = excluded.vetor,
                    amostras = excluded.amostras,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (nome, payload, int(amostras)),
            )
            conn.commit()
    log.info("Perfil de voz '%s' salvo (%d amostras).", nome, amostras)


def fundir_perfis(vetores: list[np.ndarray]) -> np.ndarray:
    if not vetores:
        return np.zeros(_N_MFCC * 2, dtype=np.float64)
    mat = np.stack([v for v in vetores if v is not None and v.size], axis=0)
    media = mat.mean(axis=0)
    norma = np.linalg.norm(media)
    if norma > 1e-9:
        media = media / norma
    return media


def mesma_voz(
    audio: np.ndarray,
    *,
    nome: str = "dono",
    limiar: float = _LIMIAR_PADRAO,
    taxa: int = 16000,
) -> tuple[bool, float]:
    """Se não há perfil, aceita qualquer voz. Com perfil, exige semelhança."""
    perfil = carregar_perfil(nome)
    if perfil is None:
        return True, 1.0
    atual = extrair_perfil(audio, taxa=taxa)
    score = _similaridade(perfil, atual)
    ok = score >= limiar
    if not ok:
        log.info("Voz não confere (score=%.2f < %.2f).", score, limiar)
    return ok, score


def gravar_amostra_wav(audio: np.ndarray, destino: Path | None = None, taxa: int = 16000) -> Path:
    """Guarda uma cópia da gravação de cadastro para auditoria."""
    import wave

    pasta = settings.data_dir / "voz"
    pasta.mkdir(parents=True, exist_ok=True)
    caminho = destino or _wav_cadastro()
    pcm = np.clip(audio, -32768, 32767).astype(np.int16)
    with wave.open(str(caminho), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(taxa)
        wf.writeframes(pcm.tobytes())
    return caminho


def carregar_wav(caminho: Path | None = None, taxa: int = 16000) -> np.ndarray | None:
    import wave

    arq = caminho or _wav_cadastro()
    if not arq.exists():
        return None
    with wave.open(str(arq), "rb") as wf:
        if wf.getnchannels() != 1 or wf.getsampwidth() != 2:
            return None
        bruto = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
        if wf.getframerate() != taxa and wf.getframerate() > 0:
            # Reamostra linear simples para 16 kHz.
            x_velho = np.linspace(0, 1, num=len(bruto), endpoint=False)
            x_novo = np.linspace(0, 1, num=int(len(bruto) * taxa / wf.getframerate()), endpoint=False)
            bruto = np.interp(x_novo, x_velho, bruto.astype(np.float64)).astype(np.int16)
    return bruto


def _reamostrar(sinal: np.ndarray, fator: float) -> np.ndarray:
    if abs(fator - 1.0) < 1e-6 or len(sinal) < 8:
        return sinal
    n = max(8, int(len(sinal) / fator))
    x_velho = np.linspace(0, 1, num=len(sinal), endpoint=False)
    x_novo = np.linspace(0, 1, num=n, endpoint=False)
    return np.interp(x_novo, x_velho, sinal.astype(np.float64)).astype(sinal.dtype)


def _variar(sinal: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Gera uma variação sintética da voz (tom, ritmo, ganho, ruído leve)."""
    out = sinal.astype(np.float64)
    tom = float(rng.uniform(0.94, 1.06))
    ritmo = float(rng.uniform(0.92, 1.08))
    out = _reamostrar(out, tom)
    out = _reamostrar(out, 1.0 / ritmo)
    ganho = float(rng.uniform(0.75, 1.25))
    out *= ganho
    if rng.random() < 0.7:
        ruido = rng.normal(0, float(np.std(out) * rng.uniform(0.01, 0.04)), size=out.shape)
        out = out + ruido
    # Equalização leve (ênfase em médios da fala).
    if len(out) > 64:
        kernel = np.array([0.15, 0.7, 0.15], dtype=np.float64)
        out = np.convolve(out, kernel, mode="same")
    pico = np.max(np.abs(out)) + 1e-9
    out = out * (12000.0 / pico)
    return np.clip(out, -32768, 32767).astype(np.int16)


def _recortes(sinal: np.ndarray, taxa: int = 16000, janela_s: float = 2.2) -> list[np.ndarray]:
    janela = int(janela_s * taxa)
    if len(sinal) < janela:
        return [sinal] if len(sinal) > taxa // 2 else []
    passo = janela // 2
    return [sinal[i : i + janela] for i in range(0, len(sinal) - janela, passo)]


def sintetizar_voz_dono(*, nome: str = "dono", variacoes: int = 24, taxa: int = 16000) -> dict:
    """Usa a gravação real + variações sintéticas para reforçar o reconhecimento."""
    audio = carregar_wav(taxa=taxa)
    if audio is None or len(audio) < taxa * 3:
        return {
            "ok": False,
            "mensagem": "Não achei uma gravação boa. Cadastre a voz antes: diga cadastrar minha voz.",
        }

    rng = np.random.default_rng(29)
    vetores: list[np.ndarray] = []
    atual = carregar_perfil(nome)
    if atual is not None:
        vetores.append(atual)

    for pedaco in _recortes(audio, taxa=taxa):
        vetores.append(extrair_perfil(pedaco, taxa=taxa))

    geradas = 0
    for _ in range(max(8, variacoes)):
        base = audio if rng.random() < 0.4 else rng.choice(_recortes(audio, taxa=taxa) or [audio])
        sint = _variar(base, rng)
        vetores.append(extrair_perfil(sint, taxa=taxa))
        geradas += 1

    perfil = fundir_perfis(vetores)
    salvar_perfil(perfil, nome=nome, amostras=len(vetores))
    # Guarda um pacote das sintéticas para auditoria.
    try:
        pasta = settings.data_dir / "voz" / "sintese"
        pasta.mkdir(parents=True, exist_ok=True)
        amostra = _variar(audio[: min(len(audio), taxa * 4)], rng)
        gravar_amostra_wav(amostra, destino=pasta / "exemplo_sintetico.wav", taxa=taxa)
    except Exception as exc:
        log.warning("Não salvei exemplo sintético: %s", exc)

    log.info("Síntese de voz: %d vetores (%d sintéticos).", len(vetores), geradas)
    return {
        "ok": True,
        "amostras": len(vetores),
        "sinteticas": geradas,
        "mensagem": (
            f"Sintetizei a sua voz em {geradas} variações e atualizei o reconhecimento "
            f"({len(vetores)} amostras no total). Agora fica mais fácil te reconhecer."
        ),
    }
