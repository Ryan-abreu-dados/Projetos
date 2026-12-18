"""Busca por semelhança, no seu computador, sem banco.

Cada trecho da base virou um vetor (uma lista de 768 números que representa o sentido do texto).
A pergunta também vira um vetor. Textos com sentido parecido têm vetores "apontando para o mesmo lado".

As duas funções abaixo foram escritas pelo Claude a pedido do Ryan (ele preferiu assim para fechar a
Parte 4 no mesmo dia). Os comentários explicam cada passo, para ele ler e entender.
Testes: tests/test_busca_local.py  (uv run pytest tests/test_busca_local.py -q)
"""

import numpy as np


def semelhanca_cosseno(a, b) -> float:
    """Mede o quanto dois vetores apontam para o mesmo lado. Devolve um número entre -1 e 1.

    1 = mesma direção (sentido igual), 0 = nada a ver, -1 = sentidos opostos.

    A conta: (a · b) / (|a| × |b|)
      - a · b é o produto escalar: multiplica número a número e soma tudo  -> np.dot(a, b)
      - |a| é o tamanho do vetor: raiz da soma dos quadrados              -> np.linalg.norm(a)

    Por que dividir pelos tamanhos? Para só comparar a direção, não o tamanho do vetor.
    """
    a = np.asarray(a, dtype=float)    # transforma a lista em um vetor do NumPy, para fazer a conta de uma vez
    b = np.asarray(b, dtype=float)
    produto = np.dot(a, b)                           # a · b: multiplica número a número e soma tudo
    tamanhos = np.linalg.norm(a) * np.linalg.norm(b)  # |a| × |b|: quanto "mede" cada vetor
    if tamanhos == 0:                                # vetor de zeros não tem direção: evita dividir por zero
        return 0.0
    return float(produto / tamanhos)


def buscar(vetor_pergunta, indice: list[dict], k: int = 5) -> list[tuple[float, dict]]:
    """Devolve os k trechos mais parecidos com a pergunta, do mais parecido para o menos.

    indice: lista de trechos. Cada trecho é um dicionário com a chave "vetor" (a lista de números)
            e outras como "texto", "secao", "documento_id".
    Retorno: lista de pares (semelhança, trecho), ordenada da maior semelhança para a menor.

    Passos:
      1. calcule a semelhança entre vetor_pergunta e o "vetor" de cada trecho;
      2. ordene da maior para a menor;
      3. devolva só os k primeiros.
    Dica: sorted(lista, key=..., reverse=True) e fatiar com [:k].
    """
    # 1) a semelhança entre a pergunta e cada trecho, guardando o trecho junto: pares (semelhança, trecho)
    pares = [(semelhanca_cosseno(vetor_pergunta, trecho["vetor"]), trecho) for trecho in indice]
    # 2) ordena da maior semelhança para a menor (key diz "ordene pelo primeiro item do par")
    pares.sort(key=lambda par: par[0], reverse=True)
    # 3) devolve só os k primeiros. Se k for maior que o índice, devolve todos
    return pares[:k]
