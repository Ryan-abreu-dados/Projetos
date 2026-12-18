"""Carrega config/regras.json e config/mensagens.json e monta as mensagens fixas.

As regras mudam sem mexer em código. As INSTRUÇÕES DE SEGURANÇA ao modelo ficam no código (prompt.py).
"""

import json
from functools import cache

from assistente.config import RAIZ, config


@cache
def regras() -> dict:
    return json.loads((RAIZ / "config" / "regras.json").read_text(encoding="utf-8"))


@cache
def mensagens() -> dict:
    return json.loads((RAIZ / "config" / "mensagens.json").read_text(encoding="utf-8"))


def mensagem(chave: str, idioma: str) -> str:
    """Texto fixo no idioma pedido, com {email} e {linkedin} preenchidos. Idioma desconhecido cai em PT."""
    texto = mensagens()[chave]["en" if idioma == "en" else "pt"]
    c = config()["contato"]
    return texto.format(email=c["email"], linkedin=c["linkedin"])
