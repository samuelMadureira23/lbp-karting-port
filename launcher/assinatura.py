"""Assinaturas de releases do Karting. Apenas chaves públicas pertencem aqui."""
import base64
import hashlib
import re

import manifesto
import nucleo as _nucleo

SIG_NAME = "SHA256SUMS.txt.sig"
CABECALHO = "lbpk-port-sig 1"
CONFIG = manifesto.M["atualizacao"]
CHAVES_PUBLICAS = {"autor": CONFIG["chave_publica"]} if CONFIG["chave_publica"] else {}


def habilitada():
    return CONFIG["ativa"] is True and bool(re.fullmatch(r"[0-9A-Fa-f]{64}", CONFIG["chave_publica"]))


class AssinaturaInvalida(ValueError):
    pass


def mensagem(tag, sums_bytes):
    return b"lbpk-port release " + tag.encode("utf-8") + b"\n" + bytes(sums_bytes)


_nucleo.carregar_em(globals(), "assinatura_ed25519")
_nucleo.carregar_em(globals(), "assinatura_verificar")
