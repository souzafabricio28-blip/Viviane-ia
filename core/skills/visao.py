"""Lê a tela deste computador: a janela da frente e o texto visível.

Não depende de modelo de imagem na nuvem. O print fica em data/prints
e o texto sai do reconhecimento do Windows.
"""

from __future__ import annotations

import ctypes
from datetime import datetime
from pathlib import Path

from core.settings import settings


def capturar_tela() -> Path:
    pasta = Path(settings.data_dir) / "prints"
    pasta.mkdir(parents=True, exist_ok=True)
    caminho = pasta / f"print_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    from PIL import ImageGrab

    ImageGrab.grab(all_screens=False).save(caminho, "PNG")
    return caminho


def janela_da_frente() -> str:
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value.strip()


def descrever_tela(janela: str, linhas: list[dict]) -> str:
    vistos: list[str] = []
    for item in linhas:
        texto = " ".join(str(item.get("t", "")).split())
        if len(texto) < 2 or texto in vistos:
            continue
        vistos.append(texto)
        if len(vistos) >= 8:
            break
    if not janela and not vistos:
        return "Não consegui ler a tela do computador."
    partes = []
    if janela:
        partes.append(f"Na frente está {janela}.")
    if vistos:
        partes.append("Eu leio: " + "; ".join(vistos) + ".")
    return " ".join(partes)


def analisar_ecra(pergunta: str = "") -> str:
    caminho = None
    try:
        caminho = capturar_tela()
        from core.skills.tvbox import ler_ocr

        return descrever_tela(janela_da_frente(), ler_ocr(caminho))
    except Exception:
        return "Não consegui ver a tela do computador."
    finally:
        if caminho is not None:
            try:
                caminho.unlink()
            except OSError:
                pass
