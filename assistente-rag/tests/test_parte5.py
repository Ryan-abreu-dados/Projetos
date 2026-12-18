"""Testes da Parte 5 sem rede: um banco de mentira na memória e um transporte HTTP de mentira."""

import json

import httpx
import pytest

from assistente import banco, indexacao
from assistente.base import Documento
from assistente.chunking import dividir_por_secao


def _doc(id_="pt/a", corpo="## P1\nUm texto longo o bastante.\n\n## P2\nOutro texto.", rotulo="A"):
    return Documento(id=id_, idioma="pt", fonte="site", titulo="Doc A", rotulo_fonte=rotulo,
                     url=None, privado=False, corpo=corpo)


class BancoFalso:
    """Imita as funções SQL: guarda documentos e trechos num dicionário."""

    def __init__(self):
        self.docs, self.chamadas = {}, []

    def instalar(self, monkeypatch):
        monkeypatch.setattr(banco, "listar_documentos", lambda **kw: [{"id": i, "hash": d["hash"]} for i, d in self.docs.items()])
        monkeypatch.setattr(banco, "substituir_documento", self.substituir)
        monkeypatch.setattr(banco, "remover_documentos", self.remover)
        monkeypatch.setattr(indexacao, "_vetores_locais", lambda: {})   # sem índice local: força o embedding

    def substituir(self, doc, trechos, **kw):
        self.chamadas.append(("substituir", doc["id"]))
        self.docs[doc["id"]] = {"hash": doc["hash"], "trechos": trechos}
        return len(trechos)

    def remover(self, ids, **kw):
        self.chamadas.append(("remover", tuple(ids)))
        for i in ids:
            self.docs.pop(i, None)
        return len(ids)


def _embed(titulo, secao, texto):
    return [0.1] * 768


def test_primeira_indexacao_envia_tudo_e_a_segunda_nao_muda_nada(monkeypatch):
    falso = BancoFalso(); falso.instalar(monkeypatch)
    docs = [_doc("pt/a"), _doc("pt/b")]
    r1 = indexacao.indexar(embed=_embed, pausa_s=0, docs=docs)
    assert (r1["novos"], r1["alterados"], r1["iguais"], r1["removidos"]) == (2, 0, 0, 0)
    assert r1["embeddings_novos"] == 4          # 2 documentos x 2 trechos
    falso.chamadas.clear()
    r2 = indexacao.indexar(embed=_embed, pausa_s=0, docs=docs)
    assert (r2["novos"], r2["alterados"], r2["iguais"]) == (0, 0, 2)
    assert falso.chamadas == []                  # idempotente: nada foi enviado


def test_documento_alterado_e_reenviado_e_removido_e_apagado(monkeypatch):
    falso = BancoFalso(); falso.instalar(monkeypatch)
    indexacao.indexar(embed=_embed, pausa_s=0, docs=[_doc("pt/a"), _doc("pt/b")])
    falso.chamadas.clear()
    r = indexacao.indexar(embed=_embed, pausa_s=0, docs=[_doc("pt/a", corpo="## P1\nTexto mudou."), ])
    assert (r["alterados"], r["removidos"]) == (1, 1)
    assert ("substituir", "pt/a") in falso.chamadas and ("remover", ("pt/b",)) in falso.chamadas


def test_conferir_nao_envia_nada(monkeypatch):
    falso = BancoFalso(); falso.instalar(monkeypatch)
    r = indexacao.indexar(somente_conferir=True, embed=_embed, pausa_s=0, docs=[_doc()])
    assert r["novos"] == 1 and falso.chamadas == []


def test_mudar_so_o_rotulo_da_fonte_tambem_reindexa():
    assert indexacao.hash_documento(_doc(rotulo="A")) != indexacao.hash_documento(_doc(rotulo="B"))


def test_trechos_enviados_tem_ordem_secao_texto_e_vetor(monkeypatch):
    falso = BancoFalso(); falso.instalar(monkeypatch)
    indexacao.indexar(embed=_embed, pausa_s=0, docs=[_doc()])
    enviados = falso.docs["pt/a"]["trechos"]
    assert [t["ordem"] for t in enviados] == [1, 2] and len(enviados[0]["embedding"]) == 768
    assert [t.secao for t in dividir_por_secao(_doc())] == ["P1", "P2"]


# ---------- cliente do banco ----------

def _cliente(resposta: httpx.Response, capturado: dict):
    def tratar(requisicao: httpx.Request) -> httpx.Response:
        capturado["req"] = requisicao
        return resposta
    return httpx.Client(transport=httpx.MockTransport(tratar))


def test_chave_vai_no_cabecalho_apikey_e_nao_em_authorization(monkeypatch):
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_FALSA")
    cap = {}
    banco.chamar("listar_documentos", cliente=_cliente(httpx.Response(200, json=[]), cap))
    req = cap["req"]
    assert req.headers["apikey"] == "sb_secret_FALSA"
    assert "authorization" not in req.headers
    assert req.url.path == "/rest/v1/rpc/listar_documentos"


def test_erro_do_banco_nao_vaza_a_chave(monkeypatch):
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_FALSA")
    cap = {}
    with pytest.raises(banco.ErroBanco) as e:
        banco.chamar("x", cliente=_cliente(httpx.Response(401, json={"message": "permission denied"}), cap))
    assert "sb_secret_FALSA" not in str(e.value) and "401" in str(e.value)


def test_sem_chave_secreta_para_com_mensagem_clara(monkeypatch):
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    monkeypatch.setattr(banco, "variavel", lambda nome: None)
    with pytest.raises(SystemExit) as e:
        banco.chamar("x", cliente=_cliente(httpx.Response(200, json=[]), {}))
    assert "SUPABASE_SECRET_KEY" in str(e.value)


def test_funcoes_python_chamam_as_funcoes_sql_certas(monkeypatch):
    chamadas = []
    monkeypatch.setattr(banco, "chamar", lambda nome, parametros=None, **kw: chamadas.append((nome, parametros)) or [])
    banco.buscar_trechos_vetor([0.1], "pt", 5)
    banco.remover_documentos(["pt/a"])
    assert chamadas[0][0] == "buscar_trechos_vetor" and chamadas[0][1]["p_idioma"] == "pt"
    assert chamadas[1] == ("remover_documentos", {"p_ids": ["pt/a"]})


def test_uma_nova_tentativa_em_erro_de_rede_e_em_5xx(monkeypatch):
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_FALSA")
    respostas = [httpx.ReadTimeout("lento"), httpx.Response(503, json={}), httpx.Response(200, json=["ok"])]
    chamadas = []

    def tratar(req):
        chamadas.append(1)
        r = respostas[len(chamadas) - 1]
        if isinstance(r, Exception):
            raise r
        return r
    cliente = httpx.Client(transport=httpx.MockTransport(tratar))
    # 1ª chamada: timeout, depois 503 -> só 2 tentativas e falha (não fica tentando para sempre)
    with pytest.raises(banco.ErroBanco):
        banco.chamar("x", cliente=cliente)
    assert len(chamadas) == 2
    # 2ª chamada: 200 de primeira
    assert banco.chamar("x", cliente=cliente) == ["ok"]
