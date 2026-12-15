"""Testes da busca local, com vetores pequenos feitos à mão (2 dimensões), em que a resposta é óbvia.

Os testes ficam PULADOS enquanto as funções do Ryan não existem. Quando ele implementar, passam a rodar.
"""

import pytest

from assistente import busca_local


def _chamar(funcao, *args, **kwargs):
    try:
        return funcao(*args, **kwargs)
    except NotImplementedError:
        pytest.skip("tarefa do Ryan: ainda não implementada")


def test_vetores_iguais_tem_semelhanca_1():
    assert _chamar(busca_local.semelhanca_cosseno, [1, 0], [1, 0]) == pytest.approx(1.0)


def test_vetores_perpendiculares_tem_semelhanca_0():
    assert _chamar(busca_local.semelhanca_cosseno, [1, 0], [0, 1]) == pytest.approx(0.0)


def test_vetores_opostos_tem_semelhanca_menos_1():
    assert _chamar(busca_local.semelhanca_cosseno, [1, 0], [-1, 0]) == pytest.approx(-1.0)


def test_tamanho_do_vetor_nao_importa():
    # [3, 0] e [1, 0] apontam para o mesmo lado: o tamanho não conta, só a direção.
    assert _chamar(busca_local.semelhanca_cosseno, [3, 0], [1, 0]) == pytest.approx(1.0)


def test_semelhanca_de_45_graus():
    assert _chamar(busca_local.semelhanca_cosseno, [1, 0], [1, 1]) == pytest.approx(0.7071, abs=1e-3)


INDICE = [
    {"id": "longe", "vetor": [0, 1]},
    {"id": "igual", "vetor": [1, 0]},
    {"id": "perto", "vetor": [1, 0.2]},
    {"id": "oposto", "vetor": [-1, 0]},
]


def test_buscar_devolve_os_mais_parecidos_em_ordem():
    achados = _chamar(busca_local.buscar, [1, 0], INDICE, k=2)
    assert [t["id"] for _, t in achados] == ["igual", "perto"]


def test_buscar_devolve_a_semelhanca_junto():
    achados = _chamar(busca_local.buscar, [1, 0], INDICE, k=1)
    semelhanca, trecho = achados[0]
    assert trecho["id"] == "igual"
    assert semelhanca == pytest.approx(1.0)


def test_buscar_com_k_maior_que_o_indice_devolve_todos():
    achados = _chamar(busca_local.buscar, [1, 0], INDICE, k=10)
    assert len(achados) == 4
    assert achados[-1][1]["id"] == "oposto"
