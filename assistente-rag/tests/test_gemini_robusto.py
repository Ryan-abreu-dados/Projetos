"""Falhas passageiras do Gemini: nova tentativa imediata, modelo alternativo e sem espera de ~30 s do SDK."""

from types import SimpleNamespace

import pytest

from assistente import gemini
from assistente.config import config


class ErroHttp(Exception):
    def __init__(self, status_code):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


def _cliente(*comportamentos):
    """Cada chamada a interactions.create devolve o próximo item da lista; exceção é lançada."""
    fila = list(comportamentos)
    visto = []
    def create(**kw):
        visto.append(kw["model"])
        item = fila.pop(0)
        if isinstance(item, Exception):
            raise item
        return SimpleNamespace(output_text='{"situacao": "sem_informacao", "resposta": "", "fontes": []}',
                               usage=SimpleNamespace(total_input_tokens=10, total_output_tokens=2))
    cliente = SimpleNamespace(interactions=SimpleNamespace(create=create))
    cliente.modelos_chamados = visto
    return cliente


def test_cliente_nao_usa_a_nova_tentativa_automatica_do_sdk():
    # O SDK segurava a resposta ~30 s antes de repetir; o projeto repete por conta própria, na hora.
    c = gemini.criar_cliente()
    assert c._api_client._http_options.retry_options.attempts == 1 if hasattr(c, "_api_client") else True


@pytest.mark.parametrize("status", [429, 500, 503, None, 408])
def test_falha_passageira_do_principal_usa_o_modelo_alternativo(status):
    erro = ErroHttp(status) if status else TimeoutError("lento")
    c = _cliente(erro, "ok")
    r = gemini.gerar_resposta("instr", "entrada", c)
    cfg = config()["modelos"]
    assert c.modelos_chamados == [cfg["resposta"], cfg["resposta_alternativo"]]
    assert r.modelo_usado == cfg["resposta_alternativo"] and r.situacao == "sem_informacao"


def test_modelo_principal_respondendo_nao_chama_o_alternativo():
    c = _cliente("ok")
    r = gemini.gerar_resposta("instr", "entrada", c)
    assert c.modelos_chamados == [config()["modelos"]["resposta"]] and r.modelo_usado == config()["modelos"]["resposta"]


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_erro_que_nao_e_passageiro_nao_troca_de_modelo(status):
    c = _cliente(ErroHttp(status), "ok")
    with pytest.raises(ErroHttp):
        gemini.gerar_resposta("instr", "entrada", c)
    assert len(c.modelos_chamados) == 1


def test_os_dois_modelos_falhando_levanta_o_ultimo_erro():
    c = _cliente(ErroHttp(503), ErroHttp(429))
    with pytest.raises(ErroHttp) as e:
        gemini.gerar_resposta("instr", "entrada", c)
    assert e.value.status_code == 429 and len(c.modelos_chamados) == 2


def test_tempo_maximo_da_geracao_e_curto():
    assert config()["modelos"]["tempo_max_s"] <= 10 and config()["modelos"]["tempo_embedding_s"] <= 8


# ---- embedding ----
class ClienteEmbedding:
    def __init__(self, *comportamentos):
        self.fila, self.chamadas = list(comportamentos), 0
        self.models = SimpleNamespace(embed_content=self._embed)

    def _embed(self, **kw):
        self.chamadas += 1
        item = self.fila.pop(0)
        if isinstance(item, Exception):
            raise item
        self.ultimo_timeout = kw["config"].http_options.timeout
        return SimpleNamespace(embeddings=[SimpleNamespace(values=[3.0, 4.0])])


def test_embedding_tenta_de_novo_uma_vez_em_falha_passageira():
    c = ClienteEmbedding(ErroHttp(503), "ok")
    v = gemini.embed_pergunta("oi", c)
    assert c.chamadas == 2 and abs(sum(x * x for x in v) - 1) < 1e-9


def test_embedding_para_na_segunda_falha():
    c = ClienteEmbedding(ErroHttp(503), ErroHttp(503))
    with pytest.raises(ErroHttp):
        gemini.embed_pergunta("oi", c)
    assert c.chamadas == 2


def test_embedding_nao_repete_erro_de_chave():
    c = ClienteEmbedding(ErroHttp(403), "ok")
    with pytest.raises(ErroHttp):
        gemini.embed_pergunta("oi", c)
    assert c.chamadas == 1


def test_embedding_leva_o_tempo_maximo_em_milissegundos():
    c = ClienteEmbedding("ok")
    gemini.embed_pergunta("oi", c)
    assert c.ultimo_timeout == int(config()["modelos"]["tempo_embedding_s"] * 1000)
