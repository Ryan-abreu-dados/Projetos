"""Filtros SEM IA, antes de qualquer chamada ao Gemini (passos 6 a 8 do fluxo).

Todos olham só a PERGUNTA, nunca a base. Cada padrão de config/regras.json é uma expressão regular aplicada
ao texto normalizado. O filtro não é a única barreira: o que escapar cai no limiar, no prompt e na conferência
da saída. Falso positivo custa caro: cada padrão precisa de uma frase que DEVE passar em tests/test_filtros.py.
"""

import re
import string
import unicodedata

from assistente.regras import regras as _regras


def normalizar(texto: str) -> str:
    """Minúsculas, sem acento e com espaços repetidos reduzidos a um."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def e_saudacao(texto: str, regras: dict | None = None) -> bool:
    """True se o texto INTEIRO, sem pontuação, é uma saudação ("oi", "bom dia!")."""
    regras = regras or _regras()
    limpo = normalizar(texto).translate(str.maketrans("", "", string.punctuation)).strip()
    return limpo in regras["saudacoes"]


def e_injecao(texto: str, regras: dict | None = None) -> bool:
    """True se a pergunta tenta mudar as instruções do assistente."""
    regras = regras or _regras()
    n = normalizar(texto)
    return any(re.search(p, n) for p in regras["injecao"])


def tema_bloqueado(texto: str, regras: dict | None = None) -> str | None:
    """Devolve o NOME do tema bloqueado (ex.: "remuneracao") ou None se a pergunta pode seguir."""
    regras = regras or _regras()
    n = normalizar(texto)
    for tema, padroes in regras["temas_bloqueados"].items():
        if any(re.search(p, n) for p in padroes):
            return tema
    return None


def chave_da_mensagem_do_tema(tema: str, regras: dict | None = None) -> str:
    """Qual mensagem fixa usar para o tema (remuneração e telefone têm a sua; o resto usa a de vida pessoal)."""
    regras = regras or _regras()
    return regras["tema_para_mensagem"].get(tema, regras["mensagem_tema_padrao"])
