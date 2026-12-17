"""Detecção simples de português ou inglês, por palavras comuns. Empate: usa o idioma da página."""

import re

from assistente.filtros import normalizar

PALAVRAS_PT = {
    "de", "que", "ele", "ela", "qual", "quais", "como", "quando", "onde", "porque", "voce", "tem", "trabalha",
    "trabalhou", "ja", "uma", "um", "para", "com", "nao", "sim", "em", "os", "as", "do", "da", "dos", "das",
    "foi", "esta", "sao", "pode", "fala", "faz", "fez", "usa", "mora", "quer", "seu", "sua", "dele", "agora",
    "ainda", "muito", "ola", "oi", "quem", "qual", "projeto", "projetos", "experiencia", "formacao",
}
PALAVRAS_EN = {
    "the", "is", "are", "what", "does", "did", "he", "his", "how", "when", "where", "you", "have", "has",
    "with", "work", "works", "worked", "any", "of", "and", "in", "to", "who", "which", "can", "could", "was",
    "ryan's", "about", "tell", "me", "currently", "ever", "his", "from", "much", "many", "live", "speak",
    "hi", "hello", "hey", "project", "projects", "experience", "education",
}


def detectar_idioma(pergunta: str, idioma_pagina: str = "pt") -> str:
    """Devolve "pt" ou "en". Conta as palavras de cada idioma; se empatar, usa o idioma da página."""
    palavras = re.findall(r"[a-z']+", normalizar(pergunta))
    pt = sum(1 for p in palavras if p in PALAVRAS_PT)
    en = sum(1 for p in palavras if p in PALAVRAS_EN)
    if pt == en:
        return idioma_pagina if idioma_pagina in ("pt", "en") else "pt"
    return "pt" if pt > en else "en"
