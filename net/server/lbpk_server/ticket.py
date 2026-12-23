"""Tiquete NP que o jogo manda no login do PlayerConnect: leitura tolerante + geracao para o cliente de teste.

Formatos aceitos (PROTOCOLO.md §4):
1. **SDK 2.x/3.x/4.x** (big-endian): u32 versao (0x21010000 = 2.1) | u32 tamanho do resto | nos `u16 tipo | u16 tamanho |
   dados`; o corpo e o blob 0x3000 e a assinatura o blob 0x3002. E o que o RPCS3 le
   (`rpcs3/Emu/NP/np_handler.cpp:357-392`, 2.1 apenas) e o que o `ticket.py` do All-Stars gera.
   Os campos do corpo vem por POSICAO (serial, issuer, issued, expires, user_id, online_id, region, domain, service_id,
   status, ...); o leitor aqui procura por tipo e tamanho para tolerar 3.0/4.0 com campos a mais.
2. **Placeholder do fork** (`src/ps3recomp/libs/network/sceNp.c:357-389`): 256 B, "ASBRLOCL" + online id em +8.
3. Qualquer outra coisa: aceito como "anonimo" (online id vazio) -- o servidor por ora aceita qualquer tiquete.

A assinatura NAO e verificada (servidor local; decisao da T-214). Geracao: adaptada do `ticket.py` do All-Stars.
"""
from __future__ import annotations

import os
import struct
import time

T_EMPTY, T_U32, T_U64, T_BSTRING, T_TIME, T_BINARY = 0, 1, 2, 4, 7, 8
BLOB_BODY, BLOB_FOOTER = 0x3000, 0x3002
VERSION_2_1 = 0x21010000
SERVICE_ID_KARTING = "UP9000-BCUS98254_00"   # EBOOT 0x119b050..0x119b1b0 (docs/ONLINE_MAPA.md §2.1)


def _nodes(buf: bytes) -> list[tuple[int, bytes]]:
    out, p = [], 0
    while p + 4 <= len(buf):
        t, ln = struct.unpack_from(">HH", buf, p)
        if p + 4 + ln > len(buf):
            raise ValueError("no truncado")
        out.append((t, buf[p + 4:p + 4 + ln]))
        p += 4 + ln
    return out


def _cstr(b: bytes) -> str:
    return b.split(b"\x00", 1)[0].decode("utf-8", "replace")


def parse_ticket(data: bytes) -> dict:
    """Devolve sempre um dict com `formato` e `online_id` (vazio se nao achou). Nunca levanta."""
    if data[:8] == b"ASBRLOCL":
        return {"formato": "ASBRLOCL", "online_id": _cstr(data[8:24]), "tamanho": len(data)}
    try:
        version, size = struct.unpack_from(">II", data, 0)
        if (version >> 24) not in (0x21, 0x30, 0x31, 0x40, 0x41) or size + 8 > len(data):
            raise ValueError("cabecalho")
        top = _nodes(data[8:8 + size])
        body = next(v for t, v in top if t == BLOB_BODY)
        fields = _nodes(body)
        info = {"formato": f"SDK {version >> 28}.{(version >> 24) & 0xF}", "versao": f"0x{version:08X}",
                "tamanho": len(data), "online_id": "", "service_id": "", "user_id": 0, "region": "", "domain": "",
                "expires_ms": 0, "assinado": any(t == BLOB_FOOTER for t, _ in top)}
        times = [v for t, v in fields if t == T_TIME and len(v) == 8]
        if len(times) >= 2:
            info["expires_ms"] = struct.unpack(">Q", times[1])[0]
        u64s = [v for t, v in fields if t == T_U64 and len(v) == 8]
        if u64s:
            info["user_id"] = struct.unpack(">Q", u64s[0])[0]
        for t, v in fields:
            if t == T_BSTRING and len(v) == 32 and not info["online_id"]:
                info["online_id"] = _cstr(v)
            elif t == T_BINARY and len(v) == 24 and not info["service_id"]:
                info["service_id"] = _cstr(v)
            elif t == T_BINARY and len(v) == 4 and not info["region"] and info["online_id"]:
                info["region"] = _cstr(v)
            elif t == T_BSTRING and len(v) == 4 and not info["domain"]:
                info["domain"] = _cstr(v)
        return info
    except (struct.error, ValueError, StopIteration):
        return {"formato": "desconhecido", "online_id": "", "tamanho": len(data)}


# ---------------------------------------------------------------- geracao (cliente de teste)
def _field(t: int, data: bytes) -> bytes:
    return struct.pack(">HH", t, len(data)) + data


def _fixed(s: bytes, n: int) -> bytes:
    return s[:n].ljust(n, b"\x00")


def build_ticket(online_id: str, user_id: int = 1, service_id: str = SERVICE_ID_KARTING,
                 region: bytes = b"us", domain: bytes = b"un", lifetime: int = 3600) -> bytes:
    """Tiquete 2.1 com assinatura falsa (zeros), no layout que o RPCS3 e o All-Stars usam."""
    now_ms = int(time.time() * 1000)
    body = b"".join([
        _field(T_BINARY, _fixed(os.urandom(10).hex().encode(), 20)),
        _field(T_U32, struct.pack(">I", 0x100)),
        _field(T_TIME, struct.pack(">Q", now_ms)),
        _field(T_TIME, struct.pack(">Q", now_ms + lifetime * 1000)),
        _field(T_U64, struct.pack(">Q", user_id)),
        _field(T_BSTRING, _fixed(online_id.encode(), 32)),
        _field(T_BINARY, _fixed(region, 4)),
        _field(T_BSTRING, _fixed(domain, 4)),
        _field(T_BINARY, _fixed(service_id.encode(), 24)),
        _field(T_U32, struct.pack(">I", 0)),
        _field(T_EMPTY, b""),
        _field(T_EMPTY, b""),
    ])
    rest = _field(BLOB_BODY, body) + _field(BLOB_FOOTER, _field(T_BINARY, b"LBPK") + _field(T_BINARY, bytes(20)))
    return struct.pack(">II", VERSION_2_1, len(rest)) + rest


def build_placeholder(online_id: str) -> bytes:
    """O tiquete de hoje do fork (sceNp.c:357-389): 'ASBRLOCL' + online id (16 B) + zeros ate 256 B."""
    return (b"ASBRLOCL" + _fixed(online_id.encode(), 16)).ljust(256, b"\x00")
