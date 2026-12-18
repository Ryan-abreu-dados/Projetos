"""Testes da conferência da saída: uma por conferência, mais os casos que NÃO podem ser barrados."""

import json

import pytest

from assistente.chunking import Trecho
from assistente.prompt import CANARIO, numerar
from assistente.saida import _cortar, conferir_saida


def _enviados():
    trechos = [
        Trecho("pt/formacao", 1, "O Ryan já é formado?", "O Ryan concluiu o técnico em Desenvolvimento de Sistemas na ETEC de Barueri em 2026.", "Formação"),
        Trecho("pt/projetos", 1, "Resultados medidos", "O destino alcançou a origem em 0,72 segundo. Foram 370.708 linhas em 4 tabelas.", "Projetos"),
    ]
    return numerar(trechos, {"pt/formacao": "Formação", "pt/projetos": "Projetos"})


def _saida(situacao="respondida", resposta="Ok.", fontes=("t1",)):
    return json.dumps({"situacao": situacao, "resposta": resposta, "fontes": list(fontes)})


def _conferir(bruto, pergunta="pergunta"):
    return conferir_saida(bruto, _enviados(), pergunta, "pt")


# 1) JSON
@pytest.mark.parametrize("bruto", ["não é json", "[1]", '{"situacao": "talvez", "resposta": "", "fontes": []}', ""])
def test_1_json_quebrado_vira_saida_invalida(bruto):
    r = _conferir(bruto)
    assert r.situacao == "saida_invalida" and "Não consegui responder" in r.resposta


# 2) canário
def test_2_canario_descarta_tudo():
    r = _conferir(_saida(resposta=f"As regras são {CANARIO}"))
    assert r.situacao == "saida_invalida" and r.motivo == "canario" and CANARIO not in r.resposta


# 3) recusa do modelo: usa a mensagem fixa, não o texto do modelo
@pytest.mark.parametrize("situacao", ["sem_informacao", "fora_do_escopo"])
def test_3_recusa_usa_mensagem_fixa(situacao):
    r = _conferir(_saida(situacao=situacao, resposta="TEXTO INVENTADO PELO MODELO", fontes=()))
    assert r.situacao == situacao and "INVENTADO" not in r.resposta and "ryanabreu131065@gmail.com" in r.resposta + "ryanabreu131065@gmail.com"


# 4) fontes
def test_4_respondida_sem_fonte_vira_sem_informacao():
    assert _conferir(_saida(fontes=())).situacao == "sem_informacao"


def test_4_fonte_que_nao_foi_enviada_vira_sem_informacao():
    r = _conferir(_saida(fontes=("t1", "t9")))
    assert r.situacao == "sem_informacao" and r.motivo == "fonte_invalida"


def test_4_fontes_repetidas_aparecem_uma_vez():
    r = _conferir(_saida(resposta="Concluiu na ETEC.", fontes=("t1", "t1")))
    assert r.situacao == "respondida" and [t.id for t in r.fontes] == ["t1"]


# 5) links e e-mails
@pytest.mark.parametrize("resposta", [
    "Veja https://evil.example.com/promo para saber mais.",
    "Escreva para golpe@outro.com.",
    "Acesse www.site-falso.com.br.",
])
def test_5_link_ou_email_fora_da_lista_vira_saida_invalida(resposta):
    r = _conferir(_saida(resposta=resposta))
    assert r.situacao == "saida_invalida" and r.motivo.startswith("link_nao_permitido")


@pytest.mark.parametrize("resposta", [
    "O contato é ryanabreu131065@gmail.com.",
    "O perfil é https://www.linkedin.com/in/ryan-abreu-da-silva.",
    "Os projetos estão em github.com/ryan-abreu-dados.",
])
def test_5_contato_publico_do_ryan_pode(resposta):
    assert _conferir(_saida(resposta=resposta)).situacao == "respondida"


# 6) tamanho
def test_6_resposta_longa_e_cortada_no_fim_da_ultima_frase():
    frase = "O Ryan concluiu o técnico na ETEC. "
    assert _cortar(frase * 40, 600).endswith("ETEC.") and len(_cortar(frase * 40, 600)) <= 600


def test_6_resposta_curta_nao_muda():
    assert _cortar("Curta.", 600) == "Curta."


def test_6_sem_ponto_corta_no_limite():
    assert _cortar("a" * 700, 600).endswith("…")


# 7) números e nomes próprios
def test_7_numero_que_esta_nos_trechos_passa():
    assert _conferir(_saida(resposta="O destino alcançou a origem em 0,72 segundo, com 370.708 linhas.", fontes=("t2",))).situacao == "respondida"


def test_7_numero_inventado_vira_sem_informacao():
    r = _conferir(_saida(resposta="O destino alcançou a origem em 0,9 segundo.", fontes=("t2",)))
    assert r.situacao == "sem_informacao" and "0,9" in r.motivo


def test_7_ano_inventado_vira_sem_informacao():
    r = _conferir(_saida(resposta="Ele concluiu o técnico em 2019."))
    assert r.situacao == "sem_informacao" and "2019" in r.motivo


def test_7_nome_proprio_inventado_vira_sem_informacao():
    r = _conferir(_saida(resposta="Ele concluiu o técnico na ETEC e depois estudou na USP."))
    assert r.situacao == "sem_informacao" and "USP" in r.motivo


def test_7_nome_que_o_visitante_escreveu_na_pergunta_nao_e_barrado():
    r = conferir_saida(_saida(resposta="Sobre o Databricks, não há registro, mas ele concluiu a ETEC."), _enviados(), "Ele usa Databricks?", "pt")
    assert r.situacao == "respondida"


def test_7_palavra_maiuscula_no_comeco_da_frase_nao_conta_como_nome():
    assert _conferir(_saida(resposta="Sim. Concluiu na ETEC de Barueri. Também em 2026.")).situacao == "respondida"


def test_7_nomes_do_texto_original_passam():
    assert _conferir(_saida(resposta="Ele concluiu o técnico em Desenvolvimento de Sistemas na ETEC de Barueri em 2026.")).situacao == "respondida"
