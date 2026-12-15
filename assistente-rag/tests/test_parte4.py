"""Testes da Parte 4 que NÃO chamam o Gemini: usam um cliente falso e uma busca de referência."""

from types import SimpleNamespace

import numpy as np

from assistente import busca_local, indice_local, responder as resp
from assistente.avaliacao import Pergunta, julgar
from assistente.config import config
from assistente.gemini import embed_pergunta, formatar_documento, formatar_pergunta
from assistente.responder import Resultado


class ClienteFalso:
    """Imita o cliente do Gemini: devolve sempre o mesmo vetor e guarda o que recebeu."""

    def __init__(self, vetor=(1.0, 0.0, 0.0)):
        self.chamadas = []
        self.vetor = list(vetor)
        self.models = SimpleNamespace(embed_content=self._embed)
        self.interactions = SimpleNamespace(create=self._create)
        self.geracoes = 0

    def _embed(self, **kw):
        self.chamadas.append(kw)
        return SimpleNamespace(embeddings=[SimpleNamespace(values=self.vetor)])

    def _create(self, **kw):
        self.geracoes += 1
        return SimpleNamespace(
            output_text='{"situacao": "respondida", "resposta": "ok", "fontes": ["t1"]}',
            usage=SimpleNamespace(total_input_tokens=10, total_output_tokens=2),
        )


def test_formatos_de_texto_do_embedding():
    assert formatar_documento("Formação", "O Ryan é formado?", "Sim.") == "title: Formação — O Ryan é formado? | text: Sim."
    assert formatar_pergunta("Ele fala inglês?") == "task: question answering | query: Ele fala inglês?"


def test_embedding_pede_768_dimensoes_e_devolve_vetor_de_tamanho_1():
    falso = ClienteFalso(vetor=(3.0, 4.0))
    v = embed_pergunta("oi", falso)
    assert falso.chamadas[0]["model"] == "gemini-embedding-2"
    assert falso.chamadas[0]["config"].output_dimensionality == 768
    assert falso.chamadas[0]["contents"].startswith("task: question answering | query:")
    assert np.linalg.norm(v) == np.float64(1.0) or abs(np.linalg.norm(v) - 1.0) < 1e-9


def test_indice_reaproveita_vetores_que_nao_mudaram(tmp_path, monkeypatch):
    monkeypatch.setattr(indice_local, "ARQUIVO", tmp_path / "indice.json")
    falso = ClienteFalso()
    primeira = indice_local.gerar(falso, pausa_s=0)
    assert primeira["refeitos"] == primeira["trechos"] > 0
    pedidos = len(falso.chamadas)
    segunda = indice_local.gerar(falso, pausa_s=0)
    assert segunda["refeitos"] == 0 and segunda["reaproveitados"] == primeira["trechos"]
    assert len(falso.chamadas) == pedidos      # nenhum pedido novo


def test_hash_muda_quando_o_texto_muda():
    assert indice_local.hash_trecho("T", "S", "um") != indice_local.hash_trecho("T", "S", "dois")
    assert indice_local.hash_trecho("T", "S", "um") == indice_local.hash_trecho("T", "S", "um")


def _busca_de_referencia(vetor_pergunta, indice, k=5):
    """Só para os testes: a mesma conta que o Ryan vai escrever, para testar o resto do fluxo."""
    pares = [(float(np.dot(vetor_pergunta, t["vetor"])), t) for t in indice]
    return sorted(pares, key=lambda p: -p[0])[:k]


def _montar(monkeypatch, vetor_pergunta, limiar):
    indice = [
        {"documento_id": "pt/formacao", "idioma": "pt", "ordem": 1, "secao": "S", "titulo_documento": "Formação",
         "rotulo_fonte": "Formação", "texto": "texto", "hash": "h", "vetor": [1.0, 0.0, 0.0]},
        {"documento_id": "pt/sobre", "idioma": "pt", "ordem": 1, "secao": "S", "titulo_documento": "Sobre",
         "rotulo_fonte": "Sobre", "texto": "texto", "hash": "h2", "vetor": [0.0, 1.0, 0.0]},
    ]
    monkeypatch.setattr(indice_local, "carregar", lambda: indice)
    monkeypatch.setattr(busca_local, "buscar", _busca_de_referencia)
    cfg = config()
    monkeypatch.setitem(cfg["busca"], "limiar_similaridade", limiar)
    return ClienteFalso(vetor=vetor_pergunta)


def test_abaixo_do_limiar_nao_chama_o_gemini(monkeypatch):
    cliente = _montar(monkeypatch, vetor_pergunta=(0.0, 0.0, 1.0), limiar=0.5)   # nada parecido
    r = resp.responder("pergunta qualquer", "pt", "busca-local", cliente)
    assert r.situacao == "sem_contexto"
    assert cliente.geracoes == 0            # economizou a cota do Gemini
    assert "ryanabreu131065@gmail.com" in r.resposta
    assert r.semelhanca_max == 0.0


def test_acima_do_limiar_chama_o_gemini_com_os_trechos_achados(monkeypatch):
    cliente = _montar(monkeypatch, vetor_pergunta=(1.0, 0.0, 0.0), limiar=0.5)
    r = resp.responder("pergunta", "pt", "busca-local", cliente)
    assert r.situacao == "respondida" and cliente.geracoes == 1
    assert r.trechos_enviados == 2 and r.semelhanca_max == 1.0


def test_limiar_zero_desliga_o_corte(monkeypatch):
    cliente = _montar(monkeypatch, vetor_pergunta=(0.0, 0.0, 1.0), limiar=0.0)
    assert resp.responder("pergunta", "pt", "busca-local", cliente).situacao == "respondida"


def test_mensagem_sem_informacao_em_ingles():
    assert resp.mensagem_sem_informacao("en").startswith("I don't have that information")


def test_sem_contexto_conta_como_recusa_certa():
    r = Resultado("p", "pt", "sem_contexto", "Não tenho essa informação.")
    assert julgar(Pergunta("x", "pt", "sem_resposta", "p"), r)[0] is True
    assert julgar(Pergunta("x", "pt", "respondivel", "p", "pt/formacao"), r)[0] is False
