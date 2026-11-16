"""Liga o computador da rede com o mesmo pacote mágico usado daqui.

O ASUS DESKTOP-11Q2L4U fica em 192.168.2.105, placa 70-4D-7B-2C-0C-F2.
A TV box não entra aqui: o Wake-on-LAN não acorda essa placa.
"""

from __future__ import annotations

import re
import socket
import subprocess
import time

_PCS = (
    {
        "nome": "DESKTOP-11Q2L4U",
        "apelido": "ASUS",
        "ip": "192.168.2.105",
        "mac": "70-4D-7B-2C-0C-F2",
        "marcas": ("asus", "desktop", "11q2l4u", "outro pc", "outro computador"),
    },
)

_LIGAR = re.compile(r"(?<![a-z])(?:ligar|liga|ligue|acordar|acorde|wake)(?![a-z])")
_MAQUINA = re.compile(r"\b(pc|computador|notebook|maquina|asus|desktop)\b")
_NAO_E_PC = ("tv box", "tvbox", " a tv", " na tv", " da tv", "caixa", "rpc")


def interpretar_rede(texto: str) -> dict | None:
    """Ligar o PC da rede. None se for a TV, o desligar deste PC, ou outra frase."""
    if any(marca in texto for marca in _NAO_E_PC):
        return None
    if not _LIGAR.search(texto):
        return None
    if not _MAQUINA.search(texto):
        return None
    return {"intent": "rede_pc", "parametros": {"acao": "ligar"}}


def _escolher(texto: str = "") -> dict:
    for pc in _PCS:
        if any(marca in texto for marca in pc["marcas"]):
            return pc
    return _PCS[0]


def enviar_wol(mac: str, broadcast: str = "192.168.2.255") -> None:
    partes = mac.replace("-", ":").split(":")
    mac_bytes = bytes(int(parte, 16) for parte in partes)
    pacote = b"\xff" * 6 + mac_bytes * 16
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    try:
        for porta in (9, 7):
            sock.sendto(pacote, (broadcast, porta))
            sock.sendto(pacote, ("255.255.255.255", porta))
    finally:
        sock.close()


def ping_host(ip: str) -> bool:
    try:
        resultado = subprocess.run(
            ["ping", "-n", "1", "-w", "700", ip],
            capture_output=True,
            text=True,
            timeout=3,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return resultado.returncode == 0


class RedePc:
    def __init__(self, ping=None, enviar=None, esperar=None):
        self._ping = ping or ping_host
        self._enviar = enviar or enviar_wol
        self._esperar = esperar or time.sleep

    def ligar(self, alvo: str = "") -> str:
        pc = _escolher(alvo)
        nome = f"{pc['apelido']} {pc['nome']}"
        if self._ping(pc["ip"]):
            return f"O {nome} já está ligado em {pc['ip']}."
        self._enviar(pc["mac"])
        for _ in range(8):
            self._esperar(2)
            if self._ping(pc["ip"]):
                return f"Liguei o {nome}. Ele respondeu em {pc['ip']}."
        return (
            f"Mandei o comando de ligar para o {nome}. "
            "Se a placa estiver em economia de energia, ele pode não acordar."
        )
