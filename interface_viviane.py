from __future__ import annotations

import logging
import math
import os
import re
import sys
import threading
import time
import tkinter as tk
import traceback
import webbrowser
from datetime import datetime

_PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

import customtkinter as ctk

from core.assistant import Assistente
from core.settings import settings

log = logging.getLogger("VivianeApp")

ERROR_LOG = os.path.join(_PROJECT_ROOT, "logs", "error_log.txt")
os.makedirs(os.path.dirname(ERROR_LOG), exist_ok=True)

with open(ERROR_LOG, "a", encoding="utf-8") as f:
    f.write(f"[{datetime.now().isoformat()}] Interface Viviane inicializada\n")


def _configurar_log_arquivo() -> None:
    """Grava o que a escuta ouviu e decidiu em logs/viviane.log (sem janela de console)."""
    from logging.handlers import RotatingFileHandler

    caminho = os.path.join(_PROJECT_ROOT, "logs", "viviane.log")
    handler = RotatingFileHandler(caminho, maxBytes=500_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(name)s %(levelname)s %(message)s"))
    raiz = logging.getLogger("Viviane")
    raiz.setLevel(logging.INFO)
    raiz.addHandler(handler)


_configurar_log_arquivo()


def _log_error(erro: str, contexto: str = "") -> None:
    tb = traceback.format_exc() if contexto else ""
    with open(ERROR_LOG, "a", encoding="utf-8") as f:
        f.write(f"[{datetime.now().isoformat()}] {contexto}: {erro}\n{tb}\n")


# ── Visual JARVIS (Iron Man HUD / Jayse Hansen) ────────────────────────
# Ciano elétrico no preto-vidro, cantos chanfrados, âmbar só em alerta.

COLORS = {
    "bg": "#060C18",
    "panel": "#0A1524",
    "panel_alt": "#0D1C2E",
    "card": "#10263A",
    "accent": "#00CFFF",
    "accent_2": "#00FFF7",
    "accent_3": "#7AEBFF",
    "user": "#FFB020",
    "text": "#D7F7FF",
    "muted": "#5A8FA0",
    "success": "#2EE6A4",
    "warn": "#FFB020",
    "danger": "#FF3C3C",
    "border": "#1A5A70",
    "glow": "#00CFFF",
    "line": "#0E3D4F",
}

FONTE_TITULO = "Bahnschrift"
FONTE_MONO = "Consolas"

# Globo holográfico só em cianos (como no filme — sem arco-íris).
_PALETA_GLOBO = (
    (0, 207, 255),
    (0, 255, 247),
    (122, 235, 255),
    (30, 144, 255),
    (0, 180, 220),
    (100, 220, 255),
)


def _fonte(tamanho: int, negrito: bool = False, familia: str = FONTE_TITULO) -> ctk.CTkFont:
    return ctk.CTkFont(family=familia, size=tamanho, weight="bold" if negrito else "normal")


class NucleoVisual:
    """Relógio, giro e brilho compartilhados pelo HUD."""

    def __init__(self) -> None:
        self.t = 0.0
        self.angulo = 0.0
        self.pulso = 0.12

    def brilhar(self) -> None:
        self.pulso = 1.0

    def avancar(self) -> None:
        try:
            from core.amplitude import get_amplitude
            amp = get_amplitude()
        except Exception:
            amp = 0.0
        self.pulso = max(amp, self.pulso * 0.96, 0.10)
        self.t += 0.04
        self.angulo = (self.angulo + 0.045 + self.pulso * 0.07) % math.tau


class HudCore(tk.Canvas):
    """Reator central: anéis giratórios, régua de ticks, voz em barras e globo 3D colorido."""

    def __init__(self, parent, nucleo: NucleoVisual, size: int, bg: str):
        super().__init__(parent, width=size, height=size, bg=bg, highlightthickness=0, bd=0)
        self.nucleo = nucleo
        self.size = size
        self._lats = list(range(-60, 90, 30))
        self._lons = list(range(0, 360, 40))

    @staticmethod
    def _rgb(rgb, f: float) -> str:
        r, g, b = (max(0, min(255, int(v * f))) for v in rgb)
        return f"#{r:02x}{g:02x}{b:02x}"

    def desenhar(self) -> None:
        self.delete("all")
        s = self.size
        cx = cy = s / 2
        n = self.nucleo
        p = n.pulso
        t = n.t
        ciano = (0, 207, 255)

        def cor(f: float) -> str:
            return self._rgb(ciano, f)

        # Cantos de mira
        m, comp = 6, 22
        for sx, sy in ((m, m), (s - m, m), (m, s - m), (s - m, s - m)):
            dx = 1 if sx < cx else -1
            dy = 1 if sy < cy else -1
            self.create_line(sx, sy, sx + dx * comp, sy, fill=cor(0.55 + 0.4 * p), width=2)
            self.create_line(sx, sy, sx, sy + dy * comp, fill=cor(0.55 + 0.4 * p), width=2)

        # Anel externo e marcadores cardinais
        r = s * 0.475
        self.create_oval(cx - r, cy - r, cx + r, cy + r, outline=cor(0.22 + 0.35 * p))
        for k in range(4):
            a = k * math.pi / 2
            self.create_line(
                cx + math.cos(a) * r, cy + math.sin(a) * r,
                cx + math.cos(a) * (r - s * 0.035), cy + math.sin(a) * (r - s * 0.035),
                fill=cor(0.95), width=2,
            )

        # Arcos giratórios em sentidos opostos
        r2 = s * 0.44
        for k in range(3):
            self.create_arc(
                cx - r2, cy - r2, cx + r2, cy + r2,
                start=-math.degrees(t) * 1.2 + k * 120, extent=64,
                style=tk.ARC, outline=cor(0.65 + 0.35 * p), width=3,
            )
        r2b = s * 0.415
        for k in range(2):
            self.create_arc(
                cx - r2b, cy - r2b, cx + r2b, cy + r2b,
                start=math.degrees(t) * 0.9 + k * 180, extent=44,
                style=tk.ARC, outline=cor(0.4 + 0.3 * p), width=2,
            )

        # Régua de ticks
        r3 = s * 0.385
        giro = math.degrees(t) * 0.6
        for i in range(72):
            a = math.radians(i * 5 - giro)
            longo = i % 6 == 0
            tam = s * (0.028 if longo else 0.014)
            self.create_line(
                cx + math.cos(a) * r3, cy + math.sin(a) * r3,
                cx + math.cos(a) * (r3 - tam), cy + math.sin(a) * (r3 - tam),
                fill=cor(0.85 if longo else 0.3 + 0.45 * p),
            )

        # Anel pontilhado interno
        r4 = s * 0.33
        self.create_oval(cx - r4, cy - r4, cx + r4, cy + r4, outline=cor(0.3 + 0.3 * p), dash=(2, 5))

        # Barras de voz
        if p > 0.14:
            r5 = s * 0.305
            for i in range(24):
                a = math.radians(i * 15)
                v = 0.25 + 0.75 * abs(math.sin(i * 0.85 + t * 9))
                tam = s * 0.045 * min(1.0, p) * v
                base = _PALETA_GLOBO[i % len(_PALETA_GLOBO)]
                self.create_line(
                    cx + math.cos(a) * r5, cy + math.sin(a) * r5,
                    cx + math.cos(a) * (r5 + tam), cy + math.sin(a) * (r5 + tam),
                    fill=self._rgb(base, 0.6 + 0.4 * min(1.0, p)), width=2,
                )

        self._globo(cx, cy, s * 0.26, p, n.angulo)

    def _globo(self, cx: float, cy: float, raio: float, pulso: float, ang: float) -> None:
        inclinacao = 0.42

        def projetar(lat: float, lon: float):
            la = math.radians(lat)
            lo = math.radians(lon) + ang
            x = math.cos(la) * math.sin(lo)
            y = math.sin(la)
            z = math.cos(la) * math.cos(lo)
            y2 = y * math.cos(inclinacao) - z * math.sin(inclinacao)
            z2 = y * math.sin(inclinacao) + z * math.cos(inclinacao)
            escala = 1 + 0.12 * z2
            return cx + x * raio * escala, cy - y2 * raio * escala, z2

        def cor_globo(fase: float, z: float, forca: float) -> str:
            k = len(_PALETA_GLOBO)
            pos = (fase % 1.0) * (k - 1)
            i = int(pos) % k
            t = pos - int(pos)
            a, b = _PALETA_GLOBO[i], _PALETA_GLOBO[(i + 1) % k]
            luz = (0.28 + 0.72 * max(0.0, z)) * forca
            mix = tuple(a[c] + (b[c] - a[c]) * t for c in range(3))
            return self._rgb(mix, luz)

        brilho = 0.55 + pulso * 1.35

        if pulso > 0.3:
            for i, fator in enumerate((1.28, 1.42, 1.58)):
                base = _PALETA_GLOBO[int(ang * 2 + i) % len(_PALETA_GLOBO)]
                rr = raio * fator
                self.create_oval(
                    cx - rr, cy - rr, cx + rr, cy + rr,
                    outline=self._rgb(base, 0.25 + pulso * 0.75 - i * 0.12),
                    width=2 if i == 0 else 1,
                )

        segmentos = []
        for lon in self._lons:
            pts = [projetar(lat, lon) for lat in self._lats]
            for a, b in zip(pts, pts[1:]):
                segmentos.append((a, b, (lon % 360) / 360))
        for lat in self._lats:
            pts = [projetar(lat, lon) for lon in self._lons]
            pts.append(pts[0])
            for a, b in zip(pts, pts[1:]):
                segmentos.append((a, b, (lat + 90) / 180))
        segmentos.sort(key=lambda item: (item[0][2] + item[1][2]) * 0.5)

        for a, b, fase in segmentos:
            z = (a[2] + b[2]) * 0.5
            if z < -0.55:
                continue
            self.create_line(
                a[0], a[1], b[0], b[1],
                fill=cor_globo(fase, z, brilho),
                width=2 if pulso > 0.65 and z > 0 else 1,
            )

        for lat in (-30, 20, 55):
            for lon in range(0, 360, 40):
                x, y, z = projetar(lat, lon)
                if z < 0.05:
                    continue
                rr = 1.4 + pulso * 2.2
                self.create_oval(x - rr, y - rr, x + rr, y + rr, fill=cor_globo(lon / 360, z, 1.4), outline="")


# ── Componentes ────────────────────────────────────────────────────────

class MessageBubble(ctk.CTkFrame):
    """Linha de mensagem no estilo terminal HUD."""

    def __init__(self, parent, sender: str, text: str, timestamp: str,
                 is_user: bool, is_error: bool = False, on_copy=None, wrap: int = 560):
        super().__init__(parent, fg_color="transparent", height=1)
        if is_error:
            cor = COLORS["danger"]
        elif is_user:
            cor = COLORS["user"]
        else:
            cor = COLORS["accent"]

        self.grid_columnconfigure(1, weight=1)
        ctk.CTkFrame(self, width=2, height=1, fg_color=cor, corner_radius=0).grid(
            row=0, column=0, sticky="ns", padx=(2, 10), pady=2,
        )
        corpo = ctk.CTkFrame(self, fg_color="transparent", height=1)
        corpo.grid(row=0, column=1, sticky="ew")

        if is_user:
            tag = "USER"
        elif is_error:
            tag = "ALERT"
        else:
            tag = "VIVIANE"

        topo = ctk.CTkFrame(corpo, fg_color="transparent", height=1)
        topo.pack(fill="x")
        ctk.CTkLabel(
            topo, text=f"▸ {tag}  //  {sender.upper()}",
            font=_fonte(11, True, FONTE_MONO), text_color=cor,
        ).pack(side="left")
        ctk.CTkLabel(
            topo, text=timestamp, font=_fonte(10, False, FONTE_MONO), text_color=COLORS["muted"],
        ).pack(side="left", padx=(10, 0))
        if on_copy:
            ctk.CTkButton(
                topo, text="COPY", width=46, height=18, corner_radius=0,
                fg_color="transparent", hover_color=COLORS["card"],
                text_color=COLORS["muted"], font=_fonte(9, False, FONTE_MONO),
                command=lambda: on_copy(text),
            ).pack(side="right")

        ctk.CTkLabel(
            corpo, text=text, font=_fonte(13, False, FONTE_MONO),
            text_color="#FFB4BC" if is_error else COLORS["text"],
            justify="left", wraplength=wrap, anchor="w",
        ).pack(fill="x", pady=(2, 8))


class TypingIndicator(ctk.CTkFrame):
    """Indicador 'processando' animado."""

    def __init__(self, parent):
        super().__init__(parent, fg_color="transparent", height=1)
        ctk.CTkFrame(self, width=2, height=1, fg_color=COLORS["accent"], corner_radius=0).pack(
            side="left", fill="y", padx=(2, 10), pady=2,
        )
        self.label = ctk.CTkLabel(
            self, text="▸ VIVIANE  //  PROCESSING",
            font=_fonte(11, True, FONTE_MONO), text_color=COLORS["accent"],
        )
        self.label.pack(side="left", pady=6)
        self.blocos = ctk.CTkLabel(
            self, text="▪▫▫", font=_fonte(12, True, FONTE_MONO), text_color=COLORS["accent"],
        )
        self.blocos.pack(side="left", padx=8)
        self._idx = 0
        self._after_id = None
        self._animate()

    def _animate(self) -> None:
        frames = ("▪▫▫", "▫▪▫", "▫▫▪", "▫▪▫")
        try:
            self.blocos.configure(text=frames[self._idx % len(frames)])
            self._idx += 1
            self._after_id = self.after(220, self._animate)
        except Exception:
            pass

    def destroy(self) -> None:
        if self._after_id:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
        super().destroy()


def _painel(parent, **kw) -> ctk.CTkFrame:
    return ctk.CTkFrame(
        parent, fg_color=COLORS["panel"], corner_radius=0,
        border_width=1, border_color=COLORS["border"], **kw,
    )


def _brackets(parent) -> None:
    """Cantos em mira JARVIS nos quatro vértices do frame."""
    cor, bg, L = COLORS["accent"], COLORS["panel"], 14

    def canto(anchor: str) -> None:
        cv = tk.Canvas(parent, width=L + 2, height=L + 2, bg=bg, highlightthickness=0, bd=0)
        if anchor == "nw":
            cv.create_line(0, 0, L, 0, fill=cor, width=2)
            cv.create_line(0, 0, 0, L, fill=cor, width=2)
            cv.place(x=1, y=1)
        elif anchor == "ne":
            cv.create_line(L, 0, 0, 0, fill=cor, width=2)
            cv.create_line(L, 0, L, L, fill=cor, width=2)
            cv.place(relx=1.0, x=-(L + 3), y=1)
        elif anchor == "sw":
            cv.create_line(0, L, L, L, fill=cor, width=2)
            cv.create_line(0, L, 0, 0, fill=cor, width=2)
            cv.place(x=1, rely=1.0, y=-(L + 3))
        else:
            cv.create_line(L, L, 0, L, fill=cor, width=2)
            cv.create_line(L, L, L, 0, fill=cor, width=2)
            cv.place(relx=1.0, rely=1.0, x=-(L + 3), y=-(L + 3))

    for a in ("nw", "ne", "sw", "se"):
        canto(a)


# ── Configurações ──────────────────────────────────────────────────────

_CHAVES_ENV = {
    "ai_provider": "AI_PROVIDER",
    "openai_base_url": "OPENAI_BASE_URL",
    "openai_api_key": "OPENAI_API_KEY",
    "openai_model": "OPENAI_MODEL",
    "speak_responses": "VIVIANE_SPEAK_RESPONSES",
    "tts_voice": "TTS_VOICE",
    "tts_engine": "TTS_ENGINE",
    "allow_system_actions": "ALLOW_SYSTEM_ACTIONS",
    "enable_local_web": "ENABLE_LOCAL_WEB",
    "mic_continuo": "VIVIANE_MIC_ATIVO",
}


class SettingsDialog(ctk.CTkToplevel):
    def __init__(self, parent, current_settings):
        super().__init__(parent, fg_color=COLORS["bg"])
        self.title("Configurações")
        self.geometry("520x640")
        self.resizable(False, False)
        self.transient(parent)
        self.current = current_settings
        self.vars: dict = {}
        self._build_ui()
        self.after(100, self.grab_set)

    def _build_ui(self) -> None:
        scroll = ctk.CTkScrollableFrame(self, corner_radius=0, fg_color=COLORS["panel"])
        scroll.pack(fill="both", expand=True, padx=16, pady=(16, 8))

        self._section(scroll, "IA / PROVEDOR")
        self._combobox_row(scroll, "Provedor", "ai_provider",
                           ["openai", "groq", "gemini", "ollama", "fallback", "auto"],
                           getattr(settings, "ai_provider", "openai"))
        self._entry_row(scroll, "Base URL (OpenAI-compat)", "openai_base_url",
                        getattr(settings, "openai_base_url", ""))
        self._entry_row(scroll, "API Key", "openai_api_key",
                        getattr(settings, "openai_api_key", ""), show="*")
        self._entry_row(scroll, "Modelo", "openai_model", getattr(settings, "openai_model", ""))

        self._section(scroll, "VOZ")
        self._switch_row(scroll, "Falar respostas", "speak_responses",
                         getattr(settings, "speak_responses", True))
        self._entry_row(scroll, "Voz TTS", "tts_voice",
                        getattr(settings, "tts_voice", "pt-BR-ThalitaMultilingualNeural"))
        self._combobox_row(scroll, "Engine TTS", "tts_engine", ["edge", "sapi"],
                           getattr(settings, "tts_engine", "edge"))

        self._section(scroll, "PERMISSÕES")
        self._switch_row(scroll, "Ações de sistema", "allow_system_actions",
                         getattr(settings, "allow_system_actions", True))
        self._switch_row(scroll, "Painel web neste PC (127.0.0.1)", "enable_local_web",
                         getattr(settings, "enable_local_web", False))

        self._section(scroll, "MICROFONE")
        self._switch_row(scroll, "Microfone sempre ligado (diga \"Viviane\")", "mic_continuo",
                         getattr(settings, "mic_continuo", True))

        ctk.CTkLabel(
            self, text="Provedor, modelo e voz valem por completo depois de reiniciar a Viviane.",
            font=_fonte(11), text_color=COLORS["muted"],
        ).pack(padx=16, anchor="w")

        botoes = ctk.CTkFrame(self, fg_color="transparent")
        botoes.pack(fill="x", padx=16, pady=14)
        ctk.CTkButton(
            botoes, text="SALVAR", width=130, height=36, corner_radius=0,
            fg_color="#06303C", hover_color="#0A4A5E", border_width=1, border_color=COLORS["accent"],
            text_color=COLORS["accent"], font=_fonte(13, True), command=self._save,
        ).pack(side="right", padx=(8, 0))
        ctk.CTkButton(
            botoes, text="CANCELAR", width=130, height=36, corner_radius=0,
            fg_color="transparent", hover_color=COLORS["card"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["muted"],
            font=_fonte(13, True), command=self.destroy,
        ).pack(side="right")

    def _section(self, parent, title: str) -> None:
        ctk.CTkLabel(parent, text=f"▌{title}", font=_fonte(13, True),
                     text_color=COLORS["accent"]).pack(anchor="w", pady=(16, 6))

    def _rotulo(self, parent, label: str) -> ctk.CTkFrame:
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=4)
        ctk.CTkLabel(row, text=label, font=_fonte(11), text_color=COLORS["muted"]).pack(anchor="w")
        return row

    def _combobox_row(self, parent, label, key, values, current) -> None:
        row = self._rotulo(parent, label)
        var = ctk.StringVar(value=str(current))
        self.vars[key] = var
        ctk.CTkComboBox(row, values=values, variable=var, height=34, corner_radius=0,
                        fg_color=COLORS["panel_alt"], border_color=COLORS["border"],
                        button_color=COLORS["border"], font=_fonte(12)).pack(fill="x", pady=(4, 0))

    def _entry_row(self, parent, label, key, current, show=None) -> None:
        row = self._rotulo(parent, label)
        var = ctk.StringVar(value=str(current))
        self.vars[key] = var
        ctk.CTkEntry(row, textvariable=var, height=34, corner_radius=0,
                     fg_color=COLORS["panel_alt"], border_color=COLORS["border"],
                     font=_fonte(13), show=show or "").pack(fill="x", pady=(4, 0))

    def _switch_row(self, parent, label, key, current) -> None:
        row = self._rotulo(parent, label)
        var = ctk.BooleanVar(value=bool(current))
        self.vars[key] = var
        ctk.CTkSwitch(row, text="Ativado", variable=var, font=_fonte(12),
                      progress_color=COLORS["accent"]).pack(anchor="w", pady=(4, 0))

    def _save(self) -> None:
        for key, var in self.vars.items():
            setattr(settings, key, var.get())
        self._save_env()
        self.destroy()

    def _save_env(self) -> None:
        env_path = os.path.join(_PROJECT_ROOT, ".env")
        linhas: list[str] = []
        if os.path.exists(env_path):
            with open(env_path, "r", encoding="utf-8") as f:
                linhas = f.read().splitlines()

        novos = {}
        for chave, var in self.vars.items():
            nome = _CHAVES_ENV.get(chave)
            if not nome:
                continue
            valor = var.get()
            novos[nome] = ("true" if valor else "false") if isinstance(valor, bool) else str(valor)

        for i, linha in enumerate(linhas):
            if "=" in linha and not linha.lstrip().startswith("#"):
                nome = linha.split("=", 1)[0].strip().upper()
                if nome in novos:
                    linhas[i] = f"{nome}={novos.pop(nome)}"
        for nome, valor in novos.items():
            linhas.append(f"{nome}={valor}")

        with open(env_path, "w", encoding="utf-8") as f:
            f.write("\n".join(linhas) + "\n")


class AprendizadosDialog(ctk.CTkToplevel):
    """O que ela guardou para repetir. Dá para apagar o que entrou errado."""

    def __init__(self, parent):
        super().__init__(parent, fg_color=COLORS["bg"])
        self.title("O que ela aprendeu")
        self.geometry("560x520")
        self.minsize(420, 320)
        self.transient(parent)
        self._lista = ctk.CTkScrollableFrame(self, corner_radius=0, fg_color=COLORS["panel"])
        self._lista.pack(fill="both", expand=True, padx=16, pady=16)
        self._montar()

    def _montar(self) -> None:
        from core.blocos.banco import infos

        for item in self._lista.winfo_children():
            item.destroy()
        linhas = infos().listar()
        if not linhas:
            ctk.CTkLabel(
                self._lista, text="Ela ainda não guardou nenhum comando.",
                font=_fonte(13), text_color=COLORS["muted"],
            ).pack(anchor="w", padx=8, pady=12)
            return
        for item in linhas:
            self._linha(item)

    def _linha(self, item: dict) -> None:
        acao = str((item.get("parametros") or {}).get("acao") or item.get("intent") or "")
        frase = str(item.get("frase") or "")
        linha = ctk.CTkFrame(self._lista, fg_color="transparent")
        linha.pack(fill="x", pady=2)
        ctk.CTkLabel(
            linha, text=frase, anchor="w", font=_fonte(13), text_color=COLORS["text"],
        ).pack(side="left", fill="x", expand=True, padx=(4, 8))
        if acao:
            ctk.CTkLabel(
                linha, text=acao, anchor="e", width=110,
                font=_fonte(11, False, FONTE_MONO), text_color=COLORS["muted"],
            ).pack(side="left")
        ctk.CTkButton(
            linha, text="x", width=28, height=28, corner_radius=0,
            fg_color="transparent", hover_color=COLORS["card"],
            text_color=COLORS["muted"], font=_fonte(12, True),
            command=lambda identificador=item["id"]: self._apagar(identificador),
        ).pack(side="right")

    def _apagar(self, identificador: int) -> None:
        from core.blocos.aprendizagem import aprendiz
        from core.blocos.banco import infos

        frase = infos().apagar(identificador)
        if frase:
            aprendiz().apagar_frase(frase)
        self._montar()


# ── Janela principal ───────────────────────────────────────────────────

class VivianeApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("V.I.V.I.A.N.E  //  HUD")
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self._win_h = 700
        self._fit_to_screen()
        self._placeholder = "> aguardando comando..."

        self.colors = COLORS
        self.configure(fg_color=self.colors["bg"])

        self.assistente = None
        self.thread_ia = None
        self.thread_mic = None
        self._busy = False
        self._settings_dialog = None
        self.escuta = None
        self._em_standby = False
        self.nucleo = NucleoVisual()

        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.bind("<Control-Return>", lambda e: self.enviar_comando())
        self.bind("<Control-l>", lambda e: self._clear_chat())
        self.bind("<Control-s>", lambda e: self._open_settings())
        self.bind("<Escape>", lambda e: self._escape())

        self._build_ui()
        self._set_status("Inicializando assistente...", self.colors["warn"])
        self.after(200, self._init_assistente)

    def _fit_to_screen(self) -> None:
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        area_h = sh
        try:
            import ctypes
            from ctypes import wintypes
            rect = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(rect), 0):
                area_h = rect.bottom - rect.top
        except Exception:
            area_h = sh - 48
        # Quase tela cheia — visual desktop do GitHub J.A.R.V.I.S.
        h = max(600, area_h - 48)
        w = max(1000, sw - 16)
        self._win_h = h
        x = max(0, (sw - w) // 2)
        y = max(0, (area_h - h - 8) // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.minsize(min(1000, sw - 40), min(600, area_h - 70))

    # ── Microfone sempre ligado ────────────────────────────────────────

    def _iniciar_escuta(self) -> None:
        if self.escuta is not None:
            return
        from core.escuta import EscutaContinua

        self.escuta = EscutaContinua(
            ao_estado=self._escuta_estado,
            ao_chamar=self._escuta_chamar,
            ao_comando=self._escuta_comando,
        )

        # Abre o mic na hora. Whisper carrega em paralelo — antes ficava preso em
        # "Preparando reconhecimento de voz..." até o modelo small baixar/carregar.
        self.after(0, self._abrir_microfone_pronto)

        def carregar_modelos() -> None:
            try:
                from core.transcricao import pre_carregar
                pre_carregar("tiny")
                pre_carregar(settings.whisper_model_comando)
            except Exception as exc:
                _log_error(str(exc), "pre_carregar_whisper")

        threading.Thread(target=carregar_modelos, daemon=True, name="whisper-preload").start()

    def _abrir_microfone_pronto(self) -> None:
        if self.escuta is None:
            return
        self.escuta.iniciar()
        if not self._busy and not self._em_standby:
            self._set_status("Diga Viviane ou bata duas palmas", self.colors["success"])

    def _escuta_estado(self, estado: str) -> None:
        mapa = {
            "ouvindo": ("Diga Viviane ou bata duas palmas", self.colors["success"]),
            "acordada": ("Pode falar. Não precisa repetir o nome", self.colors["accent"]),
            "chamada": ("Pode falar. Não precisa repetir o nome", self.colors["accent"]),
            "transcrevendo": ("Entendendo...", self.colors["warn"]),
            "processando": ("Executando...", self.colors["warn"]),
            "sem_microfone": ("Microfone indisponível", self.colors["danger"]),
            "standby": ("Standby. Microfone desligado", self.colors["muted"]),
        }
        if estado not in mapa:
            return
        texto, cor = mapa[estado]
        def aplicar() -> None:
            if not self._busy or estado == "standby":
                self._set_status(texto, cor)
            if estado == "standby":
                self._em_standby = True
                self._add_message("Viviane", "Standby. Microfone desligado.", is_assistant=True)
                self._atualizar_botao_voz()
                self._atualizar_botao_standby()
        self.after(0, aplicar)

    def _escuta_chamar(self) -> None:
        """Roda na thread da escuta: responde 'Sim, Fabricio. O que deseja?' e só volta ao terminar de falar."""
        nome = getattr(settings, "user_name", "") or "usuário"
        frase = f"Sim, {nome}. O que deseja?"
        self.after(0, lambda: self._add_message("Viviane", frase, is_assistant=True))
        self.nucleo.brilhar()
        if getattr(settings, "speak_responses", True):
            from core.voice import falar
            falar(frase)

    def _escuta_comando(self, texto: str) -> None:
        """Devolve a escuta na hora, para 'parar' e 'standby' entrarem no meio da fala."""
        self.after(0, lambda: self.enviar_comando(texto, limpar_entrada=False))

    # ── Construção da UI ──────────────────────────────────────────────

    def _build_ui(self) -> None:
        """Desktop idêntico ao print do GitHub: só o jarvis1.jpg + hotspots + console ocultável."""
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.configure(fg_color="#000000")
        self.attributes("-fullscreen", False)
        try:
            self.state("zoomed")
        except Exception:
            pass

        self._cena = tk.Canvas(self, bg="#000000", highlightthickness=0, bd=0, cursor="arrow")
        self._cena.grid(row=0, column=0, sticky="nsew")
        self._cena_photo = None
        self._cena_geom = (0, 0, 0, 0)  # x,y,w,h da imagem dentro do canvas
        self.hud_core = None
        self._chat_aberto = False
        self._cena.bind("<Configure>", lambda _e: self._pintar_cena_jarvis())
        self._cena.bind("<Button-1>", self._clique_cena)
        self.after(40, self._pintar_cena_jarvis)

        # Console de voz: escondido por padrão (F2 ou clique em "jarvis display system")
        self.main = ctk.CTkFrame(
            self, width=380, height=420, corner_radius=0,
            fg_color="#0A0E14", border_width=1, border_color="#00CFFF",
        )
        self.main.grid_propagate(False)
        self.main.grid_rowconfigure(1, weight=1)
        self.main.grid_columnconfigure(0, weight=1)
        self._build_main()
        self.main.place_forget()

        # Controles mínimos (não cobrem o visual)
        barra = ctk.CTkFrame(self, height=34, corner_radius=0, fg_color="#000000")
        barra.grid(row=1, column=0, sticky="ew")
        self.status_label = ctk.CTkLabel(
            barra, text="◆  BOOT", font=_fonte(11, True, FONTE_MONO), text_color="#00CFFF",
        )
        self.status_label.pack(side="left", padx=12)
        self.voice_btn = ctk.CTkButton(
            barra, text="○ MIC", width=70, height=26, corner_radius=0,
            fg_color="transparent", hover_color="#111", border_width=1, border_color="#1A5A70",
            text_color="#00CFFF", font=_fonte(10, True, FONTE_MONO), command=self._voz_ou_parar,
        )
        self.voice_btn.pack(side="right", padx=4, pady=4)
        self.standby_btn = ctk.CTkButton(
            barra, text="○ STBY", width=64, height=26, corner_radius=0,
            fg_color="transparent", hover_color="#111", border_width=1, border_color="#444",
            text_color="#888", font=_fonte(10, True, FONTE_MONO), command=self._alternar_standby,
        )
        self.standby_btn.pack(side="right", padx=2, pady=4)
        self.modo_tv_btn = ctk.CTkButton(
            barra, text="TV", width=48, height=26, corner_radius=0, font=_fonte(10, True),
            command=lambda: self._definir_modo("tv"),
        )
        self.modo_tv_btn.pack(side="right", padx=2, pady=4)
        self.modo_pc_btn = ctk.CTkButton(
            barra, text="PC", width=48, height=26, corner_radius=0, font=_fonte(10, True),
            command=lambda: self._definir_modo("pc"),
        )
        self.modo_pc_btn.pack(side="right", padx=2, pady=4)
        ctk.CTkButton(
            barra, text="CHAT", width=56, height=26, corner_radius=0,
            fg_color="transparent", hover_color="#111", border_width=1, border_color="#00CFFF",
            text_color="#00CFFF", font=_fonte(10, True, FONTE_MONO),
            command=self._alternar_chat,
        ).pack(side="right", padx=6, pady=4)
        self._modo = "tv"
        self._pintar_modo()

        # Labels fantasma para o relógio (desenhados no canvas)
        self.date_label = None
        self.big_clock = None
        self.big_clock_ref = None
        self.clock_label = None
        self.sys_cpu = None
        self.sys_ram = None
        self.sys_hdd = None
        self.sys_pwr = None
        self.left = self
        self._vista = "favoritos"
        self.bind("<F2>", lambda _e: self._alternar_chat())
        self.bind("<F11>", lambda _e: self._tela_cheia())

        self._tick_clock()
        self._animar_hud()

    def _tela_cheia(self) -> None:
        try:
            self.attributes("-fullscreen", not self.attributes("-fullscreen"))
        except Exception:
            pass

    def _alternar_chat(self) -> None:
        self._chat_aberto = not getattr(self, "_chat_aberto", False)
        if self._chat_aberto:
            self.main.place(relx=1.0, rely=0.08, anchor="ne", x=-16)
            self.main.lift()
        else:
            self.main.place_forget()

    def _hotspots_jarvis(self) -> list[dict]:
        """Zonas clicáveis lidas do jarvis1.jpg (coordenadas 0–1)."""
        return [
            # Applications
            {"id": "applications", "box": (0.02, 0.13, 0.13, 0.19), "acao": "applications"},
            # Ícones ao lado de Applications (explorer / música / mail)
            {"id": "app_folder", "box": (0.13, 0.13, 0.17, 0.19), "acao": "abrir_explorer"},
            {"id": "app_music", "box": (0.17, 0.13, 0.21, 0.19), "acao": "media_play"},
            {"id": "app_mail", "box": (0.21, 0.13, 0.25, 0.19), "acao": "abrir_url", "url": "https://mail.google.com"},
            # Player iTunes / mídia
            {"id": "media_prev", "box": (0.03, 0.20, 0.07, 0.28), "acao": "media_prev"},
            {"id": "media_play", "box": (0.07, 0.20, 0.12, 0.28), "acao": "media_play"},
            {"id": "media_next", "box": (0.12, 0.20, 0.16, 0.28), "acao": "media_next"},
            {"id": "media_bar", "box": (0.03, 0.26, 0.24, 0.30), "acao": "abrir_spotify"},
            # Bookmarks + redes
            {"id": "bookmarks", "box": (0.12, 0.30, 0.24, 0.36), "acao": "bookmarks"},
            {"id": "google", "box": (0.02, 0.30, 0.055, 0.36), "acao": "abrir_url", "url": "https://www.google.com"},
            {"id": "facebook", "box": (0.055, 0.30, 0.09, 0.36), "acao": "abrir_url", "url": "https://www.facebook.com"},
            {"id": "youtube", "box": (0.09, 0.30, 0.125, 0.36), "acao": "abrir_url", "url": "https://www.youtube.com"},
            # Barra de apps no topo (centro)
            {"id": "top_apps", "box": (0.32, 0.01, 0.68, 0.10), "acao": "applications"},
            # Clima / data canto superior direito
            {"id": "weather", "box": (0.78, 0.01, 0.98, 0.12), "acao": "clima"},
            # Anel HUD (jarvis display)
            {"id": "anel", "box": (0.52, 0.25, 0.78, 0.58), "acao": "chat"},
            # open config
            {"id": "config", "box": (0.70, 0.52, 0.92, 0.62), "acao": "config"},
            # Telemetria CPU/RAM
            {"id": "telemetria", "box": (0.04, 0.88, 0.45, 0.96), "acao": "diagnostico"},
            # Start circular
            {"id": "start", "box": (0.01, 0.90, 0.10, 0.99), "acao": "start_menu"},
            # Relógio → fala as horas
            {"id": "relogio", "box": (0.05, 0.07, 0.40, 0.22), "acao": "horas"},
        ]

    def _clique_cena(self, event) -> None:
        """Lê o clique na arte e dispara a ação do hotspot."""
        x0, y0, iw, ih = getattr(self, "_cena_geom", (0, 0, 1, 1))
        if iw < 2 or ih < 2:
            return
        rx = (event.x - x0) / iw
        ry = (event.y - y0) / ih
        if not (0 <= rx <= 1 and 0 <= ry <= 1):
            return
        for zona in self._hotspots_jarvis():
            x1, y1, x2, y2 = zona["box"]
            if x1 <= rx <= x2 and y1 <= ry <= y2:
                self._executar_hotspot(zona)
                return

    def _executar_hotspot(self, zona: dict) -> None:
        acao = zona.get("acao")
        self._set_status(f"HUD · {zona.get('id', acao)}", self.colors["accent"])
        if acao == "applications":
            self._menu_applications()
        elif acao == "bookmarks":
            self._menu_bookmarks()
        elif acao == "config":
            self._open_settings()
        elif acao == "chat":
            if not self._chat_aberto:
                self._alternar_chat()
        elif acao == "clima":
            self.enviar_comando("Qual a previsão do tempo em São Paulo?", limpar_entrada=False)
            if not self._chat_aberto:
                self._alternar_chat()
        elif acao == "diagnostico":
            self.enviar_comando("Faça um diagnóstico do sistema", limpar_entrada=False)
            if not self._chat_aberto:
                self._alternar_chat()
        elif acao == "horas":
            self.enviar_comando("Que horas são?", limpar_entrada=False)
            if not self._chat_aberto:
                self._alternar_chat()
        elif acao == "abrir_url":
            webbrowser.open(str(zona.get("url") or "https://www.google.com"))
        elif acao == "abrir_explorer":
            os.startfile(os.path.expanduser("~"))
        elif acao == "abrir_spotify":
            self._abrir_programa_hud("spotify")
        elif acao == "media_play":
            self._media_tecla("playpause")
        elif acao == "media_prev":
            self._media_tecla("prevtrack")
        elif acao == "media_next":
            self._media_tecla("nexttrack")
        elif acao == "start_menu":
            try:
                import pyautogui
                pyautogui.press("win")
            except Exception:
                os.system("start ")

    def _media_tecla(self, nome: str) -> None:
        try:
            import pyautogui
            pyautogui.press(nome)
            self._set_status(f"Mídia · {nome}", self.colors["success"])
        except Exception as exc:
            _log_error(str(exc), "media_tecla")
            self._set_status("Mídia indisponível", self.colors["danger"])

    def _abrir_programa_hud(self, nome: str) -> None:
        try:
            from core.skills.pc_control import PCControl
            PCControl().abrir_programa(nome)
            self._set_status(f"Abrindo {nome}", self.colors["success"])
        except Exception:
            caminhos = {
                "spotify": [
                    os.path.expandvars(r"%APPDATA%\Spotify\Spotify.exe"),
                    r"C:\Program Files\Spotify\Spotify.exe",
                ],
                "chrome": [
                    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                ],
            }
            for c in caminhos.get(nome, []):
                if os.path.isfile(c):
                    os.startfile(c)
                    return
            webbrowser.open("https://open.spotify.com")

    def _menu_applications(self) -> None:
        menu = tk.Menu(self, tearoff=0, bg="#0A0E14", fg="#00CFFF",
                       activebackground="#06303C", activeforeground="#FFFFFF",
                       font=(FONTE_MONO, 10))
        itens = [
            ("Chrome", lambda: self._abrir_programa_hud("chrome")),
            ("Explorador", lambda: os.startfile(os.path.expanduser("~"))),
            ("Calculadora", lambda: os.system("calc")),
            ("Bloco de notas", lambda: os.system("notepad")),
            ("Configurações Windows", lambda: os.system("start ms-settings:")),
            ("Spotify", lambda: self._abrir_programa_hud("spotify")),
            ("YouTube", lambda: webbrowser.open("https://www.youtube.com")),
            ("Config Viviane", self._open_settings),
        ]
        for rotulo, cmd in itens:
            menu.add_command(label=rotulo, command=cmd)
        try:
            menu.tk_popup(self.winfo_pointerx(), self.winfo_pointery())
        finally:
            menu.grab_release()

    def _menu_bookmarks(self) -> None:
        menu = tk.Menu(self, tearoff=0, bg="#0A0E14", fg="#00CFFF",
                       activebackground="#06303C", activeforeground="#FFFFFF",
                       font=(FONTE_MONO, 10))
        links = [
            ("Google", "https://www.google.com"),
            ("YouTube", "https://www.youtube.com"),
            ("GitHub Viviane", "https://github.com/souzafabricio28-blip/Viviane-ia"),
            ("J.A.R.V.I.S original", "https://github.com/GauravSingh9356/J.A.R.V.I.S"),
            ("Facebook", "https://www.facebook.com"),
            ("Gmail", "https://mail.google.com"),
            ("Maps", "https://www.google.com/maps"),
        ]
        for rotulo, url in links:
            menu.add_command(label=rotulo, command=lambda u=url: webbrowser.open(u))
        try:
            menu.tk_popup(self.winfo_pointerx(), self.winfo_pointery())
        finally:
            menu.grab_release()

    def _pintar_cena_jarvis(self) -> None:
        """Mostra jarvis1.jpg INTEIRO (contain) — visual idêntico ao GitHub."""
        cv = getattr(self, "_cena", None)
        if cv is None:
            return
        w = max(cv.winfo_width(), 2)
        h = max(cv.winfo_height(), 2)
        caminho = os.path.join(_PROJECT_ROOT, "assets", "jarvis_hud.jpg")
        if not os.path.isfile(caminho):
            caminho = os.path.join(_PROJECT_ROOT, "assets", "ref", "jarvis1.jpg")
        try:
            from PIL import Image, ImageTk, ImageDraw, ImageFont
            original = Image.open(caminho).convert("RGB")
            iw0, ih0 = original.size
            # Contain: imagem completa sem cortar (igual ao print)
            escala = min(w / iw0, h / ih0)
            nw, nh = max(1, int(iw0 * escala)), max(1, int(ih0 * escala))
            img = original.resize((nw, nh), Image.Resampling.LANCZOS)
            # Relógio e telemetria vivos por cima da arte
            draw = ImageDraw.Draw(img)
            try:
                fonte_h = ImageFont.truetype("arial.ttf", max(18, int(nh * 0.055)))
                fonte_d = ImageFont.truetype("arial.ttf", max(11, int(nh * 0.018)))
                fonte_s = ImageFont.truetype("arial.ttf", max(10, int(nh * 0.016)))
            except Exception:
                fonte_h = fonte_d = fonte_s = ImageFont.load_default()
            agora = datetime.now()
            # Apaga o horário estático da arte e escreve o atual
            cx, cy = int(nw * 0.07), int(nh * 0.09)
            draw.rectangle((cx, cy, int(nw * 0.42), int(nh * 0.22)), fill=(0, 0, 0))
            data = agora.strftime("%d-%b., %A")
            hora = agora.strftime("%I:%M %p").lstrip("0")
            draw.text((cx, cy), data, fill=(180, 220, 230), font=fonte_d)
            draw.text((cx, cy + int(nh * 0.025)), hora, fill=(245, 248, 250), font=fonte_h)
            # Reflexo
            draw.text((cx, cy + int(nh * 0.095)), hora, fill=(40, 55, 60), font=fonte_d)
            # CPU/RAM vivos (canto inferior esquerdo da arte)
            try:
                import psutil
                cpu = psutil.cpu_percent(interval=None)
                ram = psutil.virtual_memory().percent
                disco = psutil.disk_usage("C:\\").percent
                bat = psutil.sensors_battery()
                pwr = f"{bat.percent:.0f}%" if bat else "AC"
                tele = f"CPU {cpu:.0f}%    RAM {ram:.0f}%    HDD {disco:.0f}%    PWR {pwr}"
            except Exception:
                tele = "CPU --    RAM --    HDD --    PWR --"
            bx, by = int(nw * 0.06), int(nh * 0.90)
            draw.rectangle((bx, by, int(nw * 0.55), by + int(nh * 0.04)), fill=(0, 0, 0))
            draw.text((bx, by), tele, fill=(0, 207, 255), font=fonte_s)

            self._cena_photo = ImageTk.PhotoImage(img)
            x0 = (w - nw) // 2
            y0 = (h - nh) // 2
            self._cena_geom = (x0, y0, nw, nh)
            cv.delete("all")
            cv.create_rectangle(0, 0, w, h, fill="#000000", outline="")
            cv.create_image(x0, y0, anchor="nw", image=self._cena_photo, tags="fundo")
            # Dica discreta
            cv.create_text(
                w - 12, h - 10, anchor="se",
                text="F2 chat   F11 tela cheia   clique no anel",
                fill="#3A6A78", font=(FONTE_MONO, 9),
            )
        except Exception as exc:
            _log_error(str(exc), "pintar_cena_jarvis")

    def _pintar_modo(self) -> None:
        c = self.colors
        ligado = {"fg_color": c["accent"], "text_color": "#041018", "border_width": 0}
        solto = {
            "fg_color": "transparent", "text_color": c["muted"],
            "border_width": 1, "border_color": c["border"],
        }
        self.modo_tv_btn.configure(**(ligado if self._modo == "tv" else solto))
        self.modo_pc_btn.configure(**(ligado if self._modo == "pc" else solto))

    def _pintar_vista(self) -> None:
        c = self.colors
        if not getattr(self, "vista_fav_btn", None) or not getattr(self, "vista_canais_btn", None):
            return
        ligado = {"fg_color": c["card"], "text_color": c["accent"], "border_width": 1, "border_color": c["accent"]}
        solto = {
            "fg_color": "transparent", "text_color": c["muted"],
            "border_width": 1, "border_color": c["border"],
        }
        fav = getattr(self, "_vista", "") == "favoritos"
        self.vista_fav_btn.configure(**(ligado if fav else solto))
        self.vista_canais_btn.configure(**(ligado if not fav else solto))

    def _definir_modo(self, modo: str, falar: bool = True) -> None:
        self._modo = modo
        if self.assistente is not None:
            self.assistente._destino_fixo = modo
        self._pintar_modo()
        if falar:
            frase = "Comandos na TV box." if modo == "tv" else "Comandos no computador."
            self._add_message("Viviane", frase, is_assistant=True)
            self._falar_texto(frase)

    def _aplicar_modo(self) -> None:
        if self.assistente is not None:
            self.assistente._destino_fixo = self._modo

    def _montar_favoritos(self) -> None:
        c = self.colors
        self.favoritos_painel = _painel(self.miolo)
        _brackets(self.favoritos_painel)
        topo = ctk.CTkFrame(self.favoritos_painel, fg_color="transparent")
        topo.pack(fill="x", padx=8, pady=(8, 4))
        ctk.CTkLabel(
            topo, text="◆  FAVORITOS", font=_fonte(11, True, FONTE_MONO), text_color=c["accent"],
        ).pack(side="left")
        self.favoritos_scroll = ctk.CTkScrollableFrame(
            self.favoritos_painel, fg_color="transparent", corner_radius=0, height=80,
            scrollbar_button_color=c["border"], scrollbar_button_hover_color=c["accent"],
        )
        self.favoritos_scroll.pack(fill="both", expand=True, padx=4, pady=(0, 6))

    def _estrela(self, parent) -> tk.Canvas:
        tela = tk.Canvas(
            parent, width=18, height=18, bg=self.colors["panel"],
            highlightthickness=0, bd=0,
        )
        pontos: list[float] = []
        for i in range(10):
            ang = -math.pi / 2 + i * math.pi / 5
            raio = 8 if i % 2 == 0 else 3.3
            pontos.extend((9 + raio * math.cos(ang), 9 + raio * math.sin(ang)))
        tela.create_polygon(pontos, fill="#FFD24A", outline="#FFD24A")
        return tela

    def _atualizar_favoritos(self) -> None:
        if getattr(self, "_vista", "") == "canais":
            return
        self._mostrar_favoritos()

    def _mostrar_favoritos(self) -> None:
        from core.skills.catalogo_tv import carregar, favoritos, nome_falado

        self._vista = "favoritos"
        nomes = favoritos()
        for item in self.favoritos_scroll.winfo_children():
            item.destroy()
        if self.lista_painel.winfo_ismapped():
            self.lista_painel.pack_forget()
        if not nomes:
            self._vista = ""
            if self.favoritos_painel.winfo_ismapped():
                self.favoritos_painel.pack_forget()
            if self.lista_painel.winfo_ismapped():
                self.lista_painel.pack_forget()
            self._pintar_vista()
            return
        canais = carregar().get("canais") or []
        for nome in nomes:
            numero = canais.index(nome) + 1 if nome in canais else 0
            linha = ctk.CTkFrame(self.favoritos_scroll, fg_color="transparent")
            linha.pack(fill="x", pady=1)
            self._estrela(linha).pack(side="left", padx=(2, 0))
            ctk.CTkButton(
                linha, text=f"{numero:>3}   {nome_falado(nome)}", anchor="w", height=30,
                corner_radius=0, fg_color="transparent", hover_color=self.colors["card"],
                text_color=self.colors["text"], font=_fonte(12, False, FONTE_MONO),
                command=lambda n=numero: self.enviar_comando(f"canal {n}"),
            ).pack(side="left", fill="x", expand=True)
            ctk.CTkButton(
                linha, text="x", width=28, height=30, corner_radius=0,
                fg_color="transparent", hover_color=self.colors["card"],
                text_color=self.colors["muted"], font=_fonte(12, True),
                command=lambda canal=nome: self._tirar_favorito(canal),
            ).pack(side="right")
        if not self.favoritos_painel.winfo_ismapped():
            self.favoritos_painel.pack(fill="both", expand=True, padx=12, pady=(8, 8))
        self._pintar_vista()

    def _tirar_favorito(self, nome: str) -> None:
        from core.skills.catalogo_tv import nome_falado, remover_favorito

        texto = remover_favorito(nome)
        self._atualizar_favoritos()
        self._add_message("Viviane", texto, is_assistant=True)
        self._falar_texto(f"Tirei {nome_falado(nome)} dos favoritos.")

    def _montar_lista_lateral(self) -> None:
        c = self.colors
        self.lista_painel = _painel(self.miolo)
        _brackets(self.lista_painel)
        topo = ctk.CTkFrame(self.lista_painel, fg_color="transparent")
        topo.pack(fill="x", padx=8, pady=(8, 4))
        ctk.CTkLabel(
            topo, text="◆  CANAIS", font=_fonte(11, True, FONTE_MONO), text_color=c["accent"],
        ).pack(side="left")
        ctk.CTkButton(
            topo, text="FECHAR", width=70, height=22, corner_radius=0,
            fg_color="transparent", hover_color=c["card"], border_width=1, border_color=c["border"],
            text_color=c["muted"], font=_fonte(11, True), command=self._fechar_coluna,
        ).pack(side="right")
        self.busca_canais = ctk.CTkEntry(
            self.lista_painel, height=30, corner_radius=0,
            fg_color=c["bg"], border_color=c["border"], text_color=c["text"],
            placeholder_text="Buscar canal ou número",
            font=_fonte(12),
        )
        self.busca_canais.pack(fill="x", padx=8, pady=(0, 4))
        self.busca_canais.bind("<KeyRelease>", lambda _evento: self._preencher_canais())
        self.lista_scroll = ctk.CTkScrollableFrame(
            self.lista_painel, fg_color="transparent", corner_radius=0, height=80,
            scrollbar_button_color=c["border"], scrollbar_button_hover_color=c["accent"],
        )
        self.lista_scroll.pack(fill="both", expand=True, padx=4, pady=(0, 6))

    def _mostrar_lista_lateral(self) -> None:
        from core.skills.catalogo_tv import carregar

        self._vista = "canais"
        if not carregar().get("canais"):
            return
        if self.favoritos_painel.winfo_ismapped():
            self.favoritos_painel.pack_forget()
        self._preencher_canais()
        if not self.lista_painel.winfo_ismapped():
            self.lista_painel.pack(fill="both", expand=True, padx=12, pady=(8, 8))
        self._pintar_vista()

    def _preencher_canais(self) -> None:
        from core.skills.catalogo_tv import carregar, nome_falado
        from core.skills.tvbox import _sem_acento

        pedido = _sem_acento(self.busca_canais.get().strip()) if hasattr(self, "busca_canais") else ""
        canais = carregar().get("canais") or []
        for item in self.lista_scroll.winfo_children():
            item.destroy()
        achou = False
        for numero, nome in enumerate(canais, start=1):
            falado = nome_falado(nome)
            if pedido.isdigit():
                if not str(numero).startswith(pedido):
                    continue
            elif pedido and pedido not in _sem_acento(falado):
                continue
            achou = True
            ctk.CTkButton(
                self.lista_scroll,
                text=f"{numero:>3}   {falado}",
                anchor="w", height=28, corner_radius=0,
                fg_color="transparent", hover_color=self.colors["card"],
                text_color=self.colors["text"], font=_fonte(12, False, FONTE_MONO),
                command=lambda n=numero: self.enviar_comando(f"canal {n}"),
            ).pack(fill="x", pady=1)
        if not achou:
            ctk.CTkLabel(
                self.lista_scroll, text="Nenhum canal com esse nome.",
                font=_fonte(12), text_color=self.colors["muted"],
            ).pack(anchor="w", padx=6, pady=8)

    def _abrir_aprendizados(self) -> None:
        janela = getattr(self, "_aprendizados_dialog", None)
        if janela is not None and janela.winfo_exists():
            janela._montar()
            janela.lift()
            return
        self._aprendizados_dialog = AprendizadosDialog(self)

    def _fechar_coluna(self) -> None:
        self._mostrar_favoritos()

    def _fechar_lista_lateral(self) -> None:
        self._fechar_coluna()

    def _build_main(self) -> None:
        """Terminal estreito à direita — o visual principal é o jarvis1.jpg."""
        c = self.colors
        self.main.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(self.main, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 2))
        ctk.CTkLabel(
            header, text="COMM LINK", font=_fonte(13, True, FONTE_MONO), text_color=c["accent"],
        ).pack(side="left")
        ctk.CTkLabel(
            header, text="VOICE", font=_fonte(9, False, FONTE_MONO), text_color=c["muted"],
        ).pack(side="right")

        self.chat_canvas = ctk.CTkScrollableFrame(
            self.main, fg_color="#070B10", corner_radius=0,
            scrollbar_button_color=c["border"], scrollbar_button_hover_color=c["accent"],
        )
        self.chat_canvas.grid(row=1, column=0, sticky="nsew", padx=8, pady=4)
        self.chat_canvas.grid_columnconfigure(0, weight=1)

        chips = ctk.CTkFrame(self.main, fg_color="transparent")
        chips.grid(row=2, column=0, sticky="ew", padx=8, pady=(0, 2))
        for texto, comando in (
            ("TIME", "Que horas são?"),
            ("WIKI", "wikipedia Iron Man"),
            ("JOKE", "conte uma piada"),
            ("CPU", "uso do cpu"),
        ):
            ctk.CTkButton(
                chips, text=texto, height=20, corner_radius=0, fg_color="transparent",
                hover_color=c["card"], border_width=1, border_color=c["border"],
                text_color=c["accent_3"], font=_fonte(8, True, FONTE_MONO), width=52,
                command=lambda cmd=comando: self._quick_send(cmd),
            ).pack(side="left", padx=(0, 3))

        input_bar = ctk.CTkFrame(self.main, fg_color="#070B10", border_width=1, border_color=c["border"])
        input_bar.grid(row=3, column=0, sticky="ew", padx=8, pady=(0, 4))
        input_bar.grid_columnconfigure(0, weight=1)
        self.entry_box = ctk.CTkTextbox(
            input_bar, height=40, corner_radius=0, fg_color="#070B10", border_width=0,
            text_color=c["muted"], font=_fonte(12, False, FONTE_MONO), wrap="word",
        )
        self.entry_box.grid(row=0, column=0, sticky="ew", padx=4, pady=4)
        self.entry_box.insert("1.0", self._placeholder)
        self.entry_box.bind("<FocusIn>", self._on_entry_focus_in)
        self.entry_box.bind("<FocusOut>", self._on_entry_focus_out)
        self.entry_box.bind("<Return>", self._on_enter)
        self.entry_box.bind("<Shift-Return>", lambda e: None)

        botoes = ctk.CTkFrame(input_bar, fg_color="transparent")
        botoes.grid(row=0, column=1, padx=(0, 4), pady=4)
        self.clear_input_btn = ctk.CTkButton(
            botoes, text="✕", width=28, height=30, corner_radius=0, fg_color="transparent",
            hover_color=c["card"], text_color=c["muted"], font=_fonte(12, True),
            command=self._clear_input,
        )
        self.clear_input_btn.pack(side="left")
        self.send_button = ctk.CTkButton(
            botoes, text="GO", width=44, height=30, corner_radius=0,
            fg_color="#06303C", hover_color="#0A4A5E", border_width=1, border_color=c["accent"],
            text_color=c["accent"], font=_fonte(11, True, FONTE_MONO), command=self.enviar_comando,
        )
        self.send_button.pack(side="left", padx=(2, 0))

        abas = ctk.CTkFrame(self.main, fg_color="transparent")
        abas.grid(row=4, column=0, sticky="ew", padx=8, pady=(0, 2))
        self.vista_fav_btn = ctk.CTkButton(
            abas, text="FAV", height=20, corner_radius=0, width=50,
            font=_fonte(9, True), command=self._mostrar_favoritos,
        )
        self.vista_fav_btn.pack(side="left", padx=(0, 3))
        self.vista_canais_btn = ctk.CTkButton(
            abas, text="TV", height=20, corner_radius=0, width=50,
            font=_fonte(9, True), command=self._mostrar_lista_lateral,
        )
        self.vista_canais_btn.pack(side="left")
        self._pintar_vista()

        self.miolo = ctk.CTkFrame(self.main, fg_color="transparent", height=90)
        self.miolo.grid(row=5, column=0, sticky="ew", padx=8, pady=(0, 6))
        self.miolo.grid_propagate(False)
        self._montar_favoritos()
        self._montar_lista_lateral()
        self._atualizar_favoritos()

    # ── Animação e relógio ─────────────────────────────────────────────

    def _tick_clock(self) -> None:
        try:
            # Relógio/CPU vivem na arte — redesenha 1x por segundo
            minuto = datetime.now().strftime("%Y%m%d%H%M%S")
            if getattr(self, "_ultimo_tick_cena", None) != minuto:
                self._ultimo_tick_cena = minuto
                self._pintar_cena_jarvis()
            self.after(1000, self._tick_clock)
        except Exception:
            pass

    def _animar_hud(self) -> None:
        try:
            self.nucleo.avancar()
            self._quadros = getattr(self, "_quadros", 0) + 1
            if self._quadros % 8 == 0:
                self._atualizar_botao_voz()
            self.after(120, self._animar_hud)
        except Exception:
            pass

    def _atualizar_telemetria(self) -> None:
        # Telemetria já é desenhada em _pintar_cena_jarvis
        return

    def _desenhar_anel_cena(self) -> None:
        """Anéis ciano estilo 'jarvis display system' sobre o Iron Man."""
        cv = getattr(self, "_cena", None)
        if cv is None or getattr(self, "_cena_photo", None) is None:
            return
        cv.delete("anel")
        w = max(cv.winfo_width(), 2)
        h = max(cv.winfo_height(), 2)
        # Posição do anel: peito/direita, como no jarvis1.jpg
        cx, cy = int(w * 0.62), int(h * 0.42)
        n = self.nucleo
        p, t = n.pulso, n.t
        cor = COLORS["accent"]

        def tom(f: float) -> str:
            r, g, b = 0, 207, 255
            return f"#{int(r*f):02x}{int(g*f):02x}{int(b*f):02x}"

        for i, raio in enumerate((118, 96, 74, 52)):
            cv.create_oval(
                cx - raio, cy - raio, cx + raio, cy + raio,
                outline=tom(0.35 + 0.2 * p - i * 0.05), width=2, tags="anel",
            )
        for k in range(3):
            cv.create_arc(
                cx - 108, cy - 108, cx + 108, cy + 108,
                start=-math.degrees(t) * 1.1 + k * 120, extent=55,
                style=tk.ARC, outline=tom(0.7 + 0.3 * p), width=3, tags="anel",
            )
        # Raios com "values" como no skin do GitHub
        for i in range(12):
            a = math.radians(i * 30 + math.degrees(t) * 0.4)
            x1 = cx + math.cos(a) * 55
            y1 = cy + math.sin(a) * 55
            x2 = cx + math.cos(a) * 130
            y2 = cy + math.sin(a) * 130
            cv.create_line(x1, y1, x2, y2, fill=tom(0.45), width=1, tags="anel")
            cv.create_text(
                cx + math.cos(a) * 145, cy + math.sin(a) * 145,
                text=f"v{i+17:02d}", fill=tom(0.55), font=(FONTE_MONO, 7), tags="anel",
            )
        cv.create_oval(cx - 10, cy - 10, cx + 10, cy + 10, fill=cor, outline="", tags="anel")
        cv.create_text(
            cx, cy + 150, text="jarvis display system",
            fill=tom(0.85), font=(FONTE_MONO, 9, "bold"), tags="anel",
        )

    # ── Voz e estado ───────────────────────────────────────────────────

    def _falar_texto(self, texto: str) -> None:
        if not texto or not getattr(settings, "speak_responses", True):
            return
        self.nucleo.brilhar()

        def run() -> None:
            try:
                from core.voice import falar
                falar(texto)
            except Exception as exc:
                _log_error(str(exc), "tts")

        threading.Thread(target=run, daemon=True).start()

    def _set_status(self, text, color=None) -> None:
        self.status_label.configure(
            text=f"◆  {str(text).upper()}", text_color=color or self.colors["muted"],
        )

    def _init_assistente(self) -> None:
        def worker() -> None:
            try:
                self.after(0, lambda: self._set_status("Carregando módulos...", self.colors["warn"]))
                self.assistente = Assistente(usar_wake_word=False)
                self.after(0, self._on_ready)
            except Exception as e:
                msg = f"Falha ao iniciar: {str(e)[:120]}"
                _log_error(msg, "init_assistente falha")
                self.after(0, lambda m=msg: self._set_status(m, self.colors["danger"]))
                self.after(0, lambda m=msg: self._add_message("Sistema", m, is_error=True))

        threading.Thread(target=worker, daemon=True).start()

    def _on_ready(self) -> None:
        self._aplicar_modo()
        self._iniciar_servidor_flask()
        self._set_status("Systems online", self.colors["success"])
        nome = getattr(settings, "user_name", "") or "usuário"
        from core.skills.jarvis import saudacao_jarvis
        saudacao = saudacao_jarvis(nome)
        self._add_message("Viviane", saudacao, is_assistant=True)
        self._falar_texto(saudacao)
        if getattr(settings, "mic_continuo", True):
            self._iniciar_escuta()
        else:
            self._set_status("Microfone desligado (use o botão)", self.colors["muted"])

    # ── Chat ───────────────────────────────────────────────────────────

    def _clear_chat(self) -> None:
        for w in self.chat_canvas.winfo_children():
            w.destroy()

    def _entry_text(self) -> str:
        texto = self.entry_box.get("1.0", "end").strip()
        if texto == self._placeholder:
            return ""
        if texto.startswith(self._placeholder):
            texto = texto[len(self._placeholder):].strip(" .")
        return texto

    def _show_placeholder(self) -> None:
        self.entry_box.delete("1.0", "end")
        self.entry_box.insert("1.0", self._placeholder)
        self.entry_box.configure(text_color=self.colors["muted"])

    def _on_entry_focus_in(self, _event=None) -> None:
        if self.entry_box.get("1.0", "end").strip() == self._placeholder:
            self.entry_box.delete("1.0", "end")
            self.entry_box.configure(text_color=self.colors["text"])

    def _on_entry_focus_out(self, _event=None) -> None:
        if not self.entry_box.get("1.0", "end").strip():
            self._show_placeholder()

    def _clear_input(self) -> None:
        self._show_placeholder()

    def _parar_fala(self) -> None:
        try:
            from core.actions.atalhos import parar_tudo
            parar_tudo()
        except Exception as exc:
            _log_error(str(exc), "parar_fala")
        self._atualizar_botao_voz()

    def _voltar_do_standby(self) -> None:
        """Digitou Viviane: liga o microfone de novo e fica esperando comando."""
        if self.escuta is None:
            self._iniciar_escuta()
            if self.escuta is not None:
                self.escuta._acordada = True
            self._em_standby = False
            self._set_status("Pode falar. Não precisa repetir o nome", self.colors["accent"])
            self._atualizar_botao_voz()
            self._atualizar_botao_standby()
            return
        self.escuta.retomar(acordada=True)
        self._em_standby = False
        self._set_status("Pode falar. Não precisa repetir o nome", self.colors["accent"])
        self._atualizar_botao_voz()
        self._atualizar_botao_standby()

    def _escape(self) -> None:
        if self._falando():
            self._parar_fala()
        else:
            self._clear_input()

    @staticmethod
    def _falando() -> bool:
        try:
            from core.voice import esta_falando
            return esta_falando()
        except Exception:
            return False

    def _voz_ou_parar(self) -> None:
        """Falando: para a fala. Quieta: liga/desliga o microfone sempre ativo."""
        if self._falando():
            self._parar_fala()
            return
        if self.escuta is None:
            self._iniciar_escuta()
        elif self.escuta.ligado:
            self.escuta.pausar()
            self._set_status("Microfone desligado", self.colors["muted"])
        else:
            self.escuta.retomar()
            self._set_status("Ouvindo... diga Viviane", self.colors["success"])
        self._atualizar_botao_voz()

    def _atualizar_botao_voz(self) -> None:
        botao = getattr(self, "voice_btn", None)
        if botao is None:
            return
        if self._falando():
            texto = "■  PARAR"
        elif self.escuta is not None and self.escuta.ligado:
            texto = "●  MIC LIGADO"
        else:
            texto = "○  MIC DESLIGADO"
        if botao.cget("text") != texto:
            botao.configure(text=texto)

    def _alternar_standby(self) -> None:
        if self._em_standby:
            self._desligar_standby()
        else:
            self._ligar_standby()

    def _ligar_standby(self) -> None:
        self._em_standby = True
        self._parar_fala()
        if self.escuta is not None:
            self.escuta.pausar()
        self._set_status("Standby. Microfone desligado", self.colors["muted"])
        self._add_message("Viviane", "Standby. Microfone desligado.", is_assistant=True)
        self._atualizar_botao_voz()
        self._atualizar_botao_standby()

    def _desligar_standby(self) -> None:
        self._em_standby = False
        self._voltar_do_standby()
        self._add_message("Viviane", "Voltei. Pode falar.", is_assistant=True)
        self._falar_texto("Voltei.")

    def _atualizar_botao_standby(self) -> None:
        botao = getattr(self, "standby_btn", None)
        if botao is None:
            return
        if self._em_standby:
            texto, cor, borda = "●  STANDBY LIGADO", self.colors["warn"], self.colors["warn"]
        else:
            texto, cor, borda = "○  STANDBY", self.colors["muted"], self.colors["muted"]
        botao.configure(text=texto, text_color=cor, border_color=borda)

    def _quick_send(self, text: str) -> None:
        self.entry_box.configure(text_color=self.colors["text"])
        self.entry_box.delete("1.0", "end")
        self.entry_box.insert("1.0", text)
        if text.endswith(" "):
            self.entry_box.focus_set()
            return
        self.enviar_comando()

    def _on_enter(self, event):
        if event.state & 0x0001:
            return None
        self.enviar_comando()
        return "break"

    def _recarregar(self) -> None:
        self._clear_chat()
        self._set_status("Recarregando...", self.colors["warn"])
        self.assistente = None
        self._init_assistente()
        self._add_message("Sistema", "Interface recarregada com sucesso.", is_user=True)

    def _open_settings(self) -> None:
        if self._settings_dialog and self._settings_dialog.winfo_exists():
            self._settings_dialog.lift()
            return
        self._settings_dialog = SettingsDialog(self, settings)

    def _wrap(self) -> int:
        largura = self.chat_canvas.winfo_width()
        return max(320, largura - 90) if largura > 200 else 560

    @staticmethod
    def _sem_markdown(texto: str) -> str:
        texto = re.sub(r"\*\*(.+?)\*\*", r"\1", texto, flags=re.DOTALL)
        texto = re.sub(r"(?<!\w)__(.+?)__(?!\w)", r"\1", texto, flags=re.DOTALL)
        texto = re.sub(r"`+", "", texto)
        texto = re.sub(r"^\s{0,3}#{1,6}\s*", "", texto, flags=re.MULTILINE)
        texto = re.sub(r"^\s*[\*\-]\s+", "• ", texto, flags=re.MULTILINE)
        return texto.replace("**", "").strip()

    def _add_message(self, sender: str, text: str, is_user: bool = False,
                     is_assistant: bool = False, is_error: bool = False) -> None:
        if not is_user:
            text = self._sem_markdown(text)
        ts = datetime.now().strftime("%H:%M:%S")
        bubble = MessageBubble(
            self.chat_canvas, sender=sender, text=text, timestamp=ts,
            is_user=is_user, is_error=is_error, wrap=self._wrap(),
            on_copy=lambda t: self._copy_to_clipboard(t),
        )
        bubble.pack(fill="x", padx=6, pady=3)
        if is_assistant or (not is_user and not is_error and sender == "Viviane"):
            self.nucleo.brilhar()
        self.after(30, self._scroll_to_bottom)

    def _copy_to_clipboard(self, text: str) -> None:
        self.clipboard_clear()
        self.clipboard_append(text)
        self._set_status("Copiado!", self.colors["success"])
        self.after(1500, lambda: self._set_status("Pronta para ajudar", self.colors["success"]))

    def _add_typing(self) -> TypingIndicator:
        indicador = TypingIndicator(self.chat_canvas)
        indicador.pack(fill="x", padx=6, pady=3)
        self.after(30, self._scroll_to_bottom)
        return indicador

    def _scroll_to_bottom(self) -> None:
        try:
            self.chat_canvas._parent_canvas.yview_moveto(1.0)
        except Exception:
            pass

    def _set_busy(self, busy: bool, status=None, color=None) -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        self.send_button.configure(state=state)
        self.clear_input_btn.configure(state=state)
        self.entry_box.configure(state=state)
        if status:
            self._set_status(status, color)

    # ── Entrada de texto ───────────────────────────────────────────────

    def enviar_comando(self, texto=None, ao_terminar=None, limpar_entrada: bool = True) -> None:
        """Envia um pedido (digitado ou falado). `ao_terminar` roda quando a resposta já foi mostrada."""

        def terminar() -> None:
            if ao_terminar:
                ao_terminar()

        if self.assistente is None:
            self._add_message("Sistema", "Aguarde, a assistente ainda está inicializando.", is_error=True)
            terminar()
            return
        if texto is None:
            texto = self._entry_text()
        if not texto:
            terminar()
            return

        from core.actions.atalhos import eh_comando_parar
        from core.escuta import pede_standby
        from core.skills.voz_dono import (
            COMANDO_FINALIZAR,
            TEXTO_CADASTRO,
            pede_cadastrar_voz,
            pede_finalizar_cadastro_voz,
            pede_sintetizar_voz,
            sintetizar_voz_dono,
        )

        if texto == "__voz_cadastrada__":
            msg = (
                "Pronto. Guardei a sua voz. "
                "Se quiser reforçar o reconhecimento, diga: sintetizar minha voz."
            )
            self._add_message("Viviane", msg, is_assistant=True)
            self._falar_texto(msg)
            terminar()
            return
        if texto == "__voz_cadastro_falhou__":
            msg = (
                "Não consegui gravar o bastante. Digite cadastrar minha voz, "
                "leia o texto inteiro e no final diga: pode gravar e guardar a minha voz no banco."
            )
            self._add_message("Viviane", msg, is_assistant=True)
            self._falar_texto(msg)
            terminar()
            return
        if pede_sintetizar_voz(texto):
            if limpar_entrada:
                self._clear_input()
            self._add_message("Você", texto, is_user=True)
            self._set_busy(True, "Sintetizando voz...", self.colors["warn"])

            def sintetizar() -> None:
                try:
                    resultado = sintetizar_voz_dono()
                    msg = str(resultado.get("mensagem") or "Pronto.")
                except Exception as exc:
                    msg = f"Não consegui sintetizar a voz: {exc}"

                def done() -> None:
                    self._add_message("Viviane", msg, is_assistant=True)
                    self._falar_texto(msg.split(".")[0] + ".")
                    self._set_busy(False, "Diga Viviane ou bata duas palmas", self.colors["success"])
                    terminar()

                self.after(0, done)

            threading.Thread(target=sintetizar, daemon=True, name="sintese-voz").start()
            return
        if pede_finalizar_cadastro_voz(texto):
            if limpar_entrada:
                self._clear_input()
            self._add_message("Você", texto, is_user=True)
            if self.escuta is not None and getattr(self.escuta, "_cadastrando", False):
                self.escuta._finalizar_cadastro_voz()
            else:
                self._add_message(
                    "Viviane",
                    "Ainda não estou no modo de cadastro. Digite cadastrar minha voz primeiro.",
                    is_assistant=True,
                )
            terminar()
            return
        if pede_cadastrar_voz(texto):
            if limpar_entrada:
                self._clear_input()
            self._add_message("Você", texto, is_user=True)
            if self.escuta is not None and hasattr(self.escuta, "_iniciar_cadastro_voz"):
                if not getattr(self.escuta, "_cadastrando", False):
                    self.escuta._iniciar_cadastro_voz()
            guia = (
                "Perfeito. Leia este texto em voz alta, sem pressa, perto do microfone. "
                "Eu só escuto — não interrompo.\n\n"
                f"{TEXTO_CADASTRO}\n\n"
                f"Quando terminar, diga: {COMANDO_FINALIZAR}"
            )
            self._add_message("Viviane", guia, is_assistant=True)
            self._falar_texto(
                "Perfeito. Leia o texto na tela até o fim. Quando terminar, diga: "
                "pode gravar e guardar a minha voz no banco."
            )
            terminar()
            return
        if pede_standby(texto):
            if limpar_entrada:
                self._clear_input()
            self._add_message("Você", texto, is_user=True)
            self._ligar_standby()
            terminar()
            return
        from core.escuta import extrair_chamada
        chamou, resto = extrair_chamada(texto)
        if chamou and (self.escuta is None or not self.escuta.ligado or not resto):
            self._voltar_do_standby()
            if not resto:
                if limpar_entrada:
                    self._clear_input()
                self._add_message("Você", texto, is_user=True)
                self._add_message("Viviane", "Voltei. Pode falar.", is_assistant=True)
                self._falar_texto("Voltei.")
                terminar()
                return
            texto = resto
        if eh_comando_parar(texto):
            self._parar_fala()
            if limpar_entrada:
                self._clear_input()
            self._add_message("Você", texto, is_user=True)
            self._add_message("Sistema", "Parei de falar.")
            terminar()
            return
        if self._busy:
            terminar()
            return

        if limpar_entrada:
            self._clear_input()
        self._add_message("Você", texto, is_user=True)
        typing = self._add_typing()
        self._set_busy(True, "Processando...", self.colors["accent"])

        def worker() -> None:
            self._aplicar_modo()
            try:
                resposta = self.assistente.executar_comando(texto, falar_resposta=False) or ""
            except Exception as e:
                resposta = f"Erro: {str(e)[:180]}"

            def done() -> None:
                try:
                    typing.destroy()
                except Exception:
                    pass
                texto_fala = resposta.strip() or "Sem resposta."
                primeira = texto_fala.splitlines()[0]
                if "favoritos, na lista ao lado" in primeira:
                    self._mostrar_favoritos()
                    texto_fala = primeira
                elif texto_fala.startswith("São ") and "\n1. " in texto_fala:
                    self._mostrar_lista_lateral()
                    texto_fala = primeira
                elif getattr(self, "_vista", "") == "favoritos":
                    self._mostrar_favoritos()
                self._add_message("Viviane", texto_fala, is_assistant=True)
                linhas = texto_fala.splitlines()
                fala = linhas[0] if len(linhas) > 4 else texto_fala
                self._falar_texto(fala)
                self._set_busy(False, "Pronta para ajudar", self.colors["success"])
                terminar()

            self.after(0, done)

        self.thread_ia = threading.Thread(target=worker, daemon=True)
        self.thread_ia.start()

    # ── Servidor Flask ─────────────────────────────────────────────────

    def _iniciar_servidor_flask(self) -> None:
        try:
            if not getattr(settings, "enable_local_web", False):
                return
            from ui.web_app import app
            host = "127.0.0.1" if getattr(settings, "local_only", True) else settings.api_host
            threading.Thread(
                target=lambda: app.run(
                    host=host,
                    port=getattr(settings, "api_port", 5000),
                    debug=False,
                    threaded=True,
                    use_reloader=False,
                ),
                daemon=True,
            ).start()
        except Exception:
            _log_error("Falha ao iniciar servidor web", "web_server_init")

    def _on_close(self) -> None:
        try:
            if self.escuta:
                self.escuta.parar()
        except Exception:
            pass
        self.parar()
        self.destroy()

    def parar(self) -> None:
        try:
            if self.assistente:
                self.assistente.parar()
        except Exception:
            pass


# ── Entry point ──────────────────────────────────────────────────────

if __name__ == "__main__":
    app = VivianeApp()
    try:
        app.mainloop()
    except KeyboardInterrupt:
        app.parar()
    finally:
        try:
            app.parar()
        except Exception:
            pass
