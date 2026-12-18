"""Identidade do visitante: token da sessão e resumo (hash) do IP. Nunca guardamos o IP, nem o token.

- O token é sorteado no servidor (secrets.token_urlsafe) e entregue ao navegador UMA vez. O banco guarda só o
  resumo SHA-256 dele: quem ler o banco não consegue usar a sessão de ninguém.
- O IP vira HMAC-SHA256(ip + data, SAL_IP): serve para limitar abusos, muda a cada dia e não volta ao IP original.
"""

import hashlib
import hmac
import secrets
from datetime import datetime
from zoneinfo import ZoneInfo

from assistente.config import variavel

TAMANHO_TOKEN = 43          # token_urlsafe(32) gera 43 caracteres


def gerar_token() -> str:
    return secrets.token_urlsafe(32)


def resumo_do_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def token_bem_formado(token: str | None) -> bool:
    """Confere o formato antes de gastar uma chamada ao banco."""
    return bool(token) and len(token) == TAMANHO_TOKEN and all(c.isalnum() or c in "-_" for c in token)


def ip_do_pedido(cabecalhos, host_do_cliente: str | None = None) -> str:
    """Na Vercel, `x-forwarded-for` é sobrescrito pela própria Vercel (não dá para forjar). Usa o 1º endereço."""
    valor = cabecalhos.get("x-forwarded-for", "")
    primeiro = valor.split(",")[0].strip()
    return primeiro or host_do_cliente or "desconhecido"


def resumo_do_ip(ip: str, data: str | None = None) -> str:
    sal = variavel("SAL_IP")
    if not sal:
        raise RuntimeError("SAL_IP não configurado")
    data = data or datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%Y-%m-%d")
    return hmac.new(sal.encode("utf-8"), f"{ip}|{data}".encode("utf-8"), hashlib.sha256).hexdigest()
