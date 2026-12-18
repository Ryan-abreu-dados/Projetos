"""Testes dos e-mails de aviso: transporte HTTP de mentira. Um aviso NUNCA pode derrubar uma resposta."""

import httpx
import pytest

from assistente import aviso


def _cliente(resposta, capturado):
    def tratar(req: httpx.Request):
        capturado["req"] = req
        if isinstance(resposta, Exception):
            raise resposta
        return resposta
    return httpx.Client(transport=httpx.MockTransport(tratar))


def test_sem_chave_nao_envia_e_nao_quebra(monkeypatch):
    monkeypatch.setattr(aviso, "variavel", lambda nome: None)
    assert aviso.avisar_identificacao("Ana", "Empresa", "RH", "ana@x.com", "pt", True) is False


def test_identificacao_vai_ao_resend_com_os_dados_e_bearer(monkeypatch):
    monkeypatch.setattr(aviso, "variavel", lambda nome: {"RESEND_API_KEY": "re_FALSA", "EMAIL_AVISO": "ryan@exemplo.com"}.get(nome))
    cap = {}
    ok = aviso.avisar_identificacao("Ana Souza", "Empresa X", "Analista", "ana@x.com", "pt", True, _cliente(httpx.Response(200, json={"id": "1"}), cap))
    req = cap["req"]
    assert ok and str(req.url) == "https://api.resend.com/emails" and req.headers["authorization"] == "Bearer re_FALSA"
    corpo = req.content.decode()
    assert "ryan@exemplo.com" in corpo and "Ana Souza" in corpo and "Empresa X" in corpo and "onboarding@resend.dev" in corpo


@pytest.mark.parametrize("resposta", [httpx.Response(403, json={}), httpx.Response(429, json={}), httpx.Response(500, json={}),
                                      httpx.ReadTimeout("lento"), httpx.ConnectError("sem rede")])
def test_qualquer_falha_e_ignorada(monkeypatch, resposta):
    monkeypatch.setattr(aviso, "variavel", lambda nome: "re_FALSA" if nome == "RESEND_API_KEY" else None)
    assert aviso.avisar_identificacao("Ana", "E", "C", "a@x.com", "pt", False, _cliente(resposta, {})) is False


def test_aviso_de_cota_diz_quanto_foi_usado(monkeypatch):
    monkeypatch.setattr(aviso, "variavel", lambda nome: "re_FALSA" if nome == "RESEND_API_KEY" else None)
    cap = {}
    assert aviso.avisar_cota(240, 300, 80, _cliente(httpx.Response(200, json={}), cap))
    corpo = cap["req"].content.decode()
    assert "240 de 300" in corpo and "80%" in corpo


def test_tempo_maximo_de_3_segundos(monkeypatch):
    monkeypatch.setattr(aviso, "variavel", lambda nome: "re_FALSA" if nome == "RESEND_API_KEY" else None)
    visto = {}
    class Cliente:
        def post(self, url, **kw):
            visto.update(kw); return httpx.Response(200, json={})
    aviso._enviar("assunto", "texto", Cliente())
    assert visto["timeout"] == 3.0
