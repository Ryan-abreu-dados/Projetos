"""Busca por semelhança, no seu computador, sem banco.

Cada trecho da base virou um vetor (uma lista de 768 números que representa o sentido do texto).
A pergunta também vira um vetor. Textos com sentido parecido têm vetores "apontando para o mesmo lado".

>>> TAREFA DO RYAN: implemente as duas funções abaixo, com NumPy. <<<
Os testes estão em tests/test_busca_local.py. Eles ficam "pulados" (skipped) até você implementar.
Rode com:  uv run pytest tests/test_busca_local.py -q
"""

import numpy as np  # noqa: F401  (você vai usar)


def semelhanca_cosseno(a, b) -> float:
    """Mede o quanto dois vetores apontam para o mesmo lado. Devolve um número entre -1 e 1.

    1 = mesma direção (sentido igual), 0 = nada a ver, -1 = sentidos opostos.

    A conta: (a · b) / (|a| × |b|)
      - a · b é o produto escalar: multiplica número a número e soma tudo  -> np.dot(a, b)
      - |a| é o tamanho do vetor: raiz da soma dos quadrados              -> np.linalg.norm(a)

    Por que dividir pelos tamanhos? Para só comparar a direção, não o tamanho do vetor.
    """
    raise NotImplementedError("Tarefa do Ryan: semelhanca_cosseno")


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
    raise NotImplementedError("Tarefa do Ryan: buscar")
