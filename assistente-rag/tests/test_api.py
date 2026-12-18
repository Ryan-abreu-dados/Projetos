"""Testes da API com o cliente de teste do FastAPI. Banco, Gemini e e-mail SIMULADOS (sem rede)."""

import json

import pytest
from fastapi.testclient import TestClient

from assistente import api, banco, identidade
from assistente.api import app, limpar_pergunta, validar_identificacao
from assistente.config import config
from assistente.responder import Resultado

TOKEN = "A" * 43
IDENT_OK = {"nome": "Ana Souza", "empresa": "Empresa Exemplo", "cargo": "Analista de RH", "email": "Ana@Exemplo.com",
            "idioma": "pt", "consentimento": True, "versao_aviso": "2026-11-v1", "site": ""}


class BancoFalso:
    def __init__(self):
        self.chamadas = []
        self.respostas = {
            "identificar": {"ok": True, "contato_id": 1, "novo": True},
            "autorizar_pergunta": {"ok": True, "contato_id": 1, "sessao_id": 1, "restantes": 7, "global_usadas": 3},
            "registrar_pergunta": 1,
            "manutencao": {"sessoes_apagadas": 3, "contadores_apagados": 41, "contatos_apagados": 0},
        }
        self.falha = set()

    def chamar(self, nome, parametros=None, **kw):
        self.chamadas.append((nome, parametros))
        if nome in self.falha:
            raise banco.ErroBanco(nome)
        return self.respostas[nome]

    def nomes(self):
        return [n for n, _ in self.chamadas]


@pytest.fixture
def ctx(monkeypatch):
    monkeypatch.setenv("SAL_IP", "sal-de-teste")
    monkeypatch.setenv("CRON_SECRET", "segredo-do-cron")
    fb = BancoFalso()
    monkeypatch.setattr(api.banco, "chamar", fb.chamar)
    avisos = []
    monkeypatch.setattr(api.aviso, "avisar_identificacao", lambda *a, **k: avisos.append(("ident", a)) or True)
    monkeypatch.setattr(api.aviso, "avisar_cota", lambda *a, **k: avisos.append(("cota", a)) or True)
    resultado = Resultado("p", "pt", "respondida", "O Ryan concluiu o técnico em 2026.",
                          fontes_exibidas=[{"rotulo": "Formação", "url": "/sobre/"}], trechos=[{"id": 1, "posicao": 1}],
                          semelhanca_max=0.85, ms=900, ms_embedding=100, ms_busca=200, ms_llm=500,
                          tokens_entrada=700, tokens_saida=50, modelo="gemini-3.5-flash-lite", versao_regras="1")
    chamado = {"n": 0}
    def responder(pergunta, idioma):
        chamado["n"] += 1
        resultado.pergunta = pergunta
        return resultado
    monkeypatch.setattr(api.fluxo, "responder", responder)
    class Ctx: pass
    c = Ctx(); c.http = TestClient(app, raise_server_exceptions=False); c.banco = fb; c.avisos = avisos
    c.resultado = resultado; c.fluxo_chamado = chamado
    return c


def chat(c, corpo=None, token=TOKEN, **cab):
    cabecalhos = {"Authorization": f"Bearer {token}"} if token else {}
    cabecalhos.update(cab)
    return c.http.post("/api/chat", json=corpo or {"pergunta": "O Ryan já é formado?", "idioma": "pt"}, headers=cabecalhos)


# ---------------- saúde ----------------
def test_saude_nao_toca_no_banco(ctx):
    r = ctx.http.get("/api/saude")
    assert r.status_code == 200 and r.json() == {"ok": True, "versao": "1.0.0"} and ctx.banco.chamadas == []


# ---------------- validação de /identificar (regras da tabela do contrato) ----------------
@pytest.mark.parametrize("campo,valor,motivo", [
    ("nome", "A", "tamanho"), ("nome", "x" * 81, "tamanho"), ("nome", "Ana\nSouza", "formato"),
    ("nome", "<img src=x onerror=alert(1)>", "formato"), ("empresa", "A<b>", "formato"),
    ("empresa", "X", "tamanho"), ("cargo", "B" * 81, "tamanho"), ("empresa", 5, "tipo"),
    ("email", "sem-arroba", "formato"), ("email", "a@b", "formato"), ("email", "a" * 120 + "@x.com", "tamanho"),
    ("idioma", "fr", "formato"), ("nome", 123, "tipo"),
])
def test_identificar_campo_invalido(campo, valor, motivo):
    contato, campos = validar_identificacao({**IDENT_OK, campo: valor})
    assert contato is None and campos == {campo: motivo}


def test_identificar_campo_ausente_e_obrigatorio():
    dados = {k: v for k, v in IDENT_OK.items() if k != "email"}
    assert validar_identificacao(dados)[1] == {"email": "obrigatorio"}


@pytest.mark.parametrize("valor", [None, "", "   ", "Não tenho", "nao tenho", "Nenhuma", "-"])
def test_instituicao_e_cargo_sao_opcionais(valor):
    contato, campos = validar_identificacao({**IDENT_OK, "empresa": valor, "cargo": valor})
    assert not campos and contato.empresa is None and contato.cargo is None


def test_instituicao_e_cargo_podem_faltar():
    dados = {k: v for k, v in IDENT_OK.items() if k not in ("empresa", "cargo")}
    contato, campos = validar_identificacao(dados)
    assert not campos and contato.empresa is None and contato.cargo is None


def test_email_vira_minusculas_e_espacos_sobram():
    contato, campos = validar_identificacao({**IDENT_OK, "email": "  ANA@Exemplo.COM ", "nome": "  Ana Souza "})
    assert not campos and contato.email == "ana@exemplo.com" and contato.nome == "Ana Souza"


def test_422_campos_invalidos_traz_quais_campos(ctx):
    r = ctx.http.post("/api/identificar", json={**IDENT_OK, "email": "ruim"})
    assert r.status_code == 422 and r.json()["erro"] == "campos_invalidos" and r.json()["campos"] == {"email": "formato"}
    assert ctx.banco.chamadas == []


@pytest.mark.parametrize("mudanca", [{"consentimento": False}, {"consentimento": "true"}, {"versao_aviso": "2020-v0"}, {"versao_aviso": ""}])
def test_422_sem_consentimento(ctx, mudanca):
    r = ctx.http.post("/api/identificar", json={**IDENT_OK, **mudanca})
    assert r.status_code == 422 and r.json()["erro"] == "sem_consentimento" and ctx.banco.chamadas == []


def test_identificar_ok_devolve_token_e_grava_so_o_resumo(ctx):
    r = ctx.http.post("/api/identificar", json=IDENT_OK, headers={"x-forwarded-for": "203.0.113.7, 10.0.0.1"})
    assert r.status_code == 200
    token = r.json()["token"]
    assert len(token) == 43 and r.json()["expira_em"].endswith("Z")
    nome, params = ctx.banco.chamadas[0]
    assert nome == "identificar" and params["p_email"] == "ana@exemplo.com"
    assert params["p_token_hash"] == identidade.resumo_do_token(token) and token not in json.dumps(params)
    assert "203.0.113.7" not in json.dumps(params)             # o IP nunca vai ao banco
    assert params["p_validade_dias"] == config()["limites"]["token_dias"]
    assert [a[0] for a in ctx.avisos] == ["ident"]


def test_campo_isca_devolve_token_falso_e_nao_grava_nada(ctx):
    r = ctx.http.post("/api/identificar", json={**IDENT_OK, "site": "http://spam.example"})
    assert r.status_code == 200 and len(r.json()["token"]) == 43
    assert ctx.banco.chamadas == [] and ctx.avisos == []


@pytest.mark.parametrize("motivo,status,chave", [("ip_dia", 429, "limite"), ("global_dia", 429, "limite")])
def test_identificar_429_limite(ctx, motivo, status, chave):
    ctx.banco.respostas["identificar"] = {"ok": False, "motivo": motivo}
    r = ctx.http.post("/api/identificar", json=IDENT_OK)
    assert r.status_code == status and r.json()["erro"] == chave and r.json()["motivo"] == motivo and ctx.avisos == []


def test_identificar_503_com_banco_fora(ctx):
    ctx.banco.falha.add("identificar")
    r = ctx.http.post("/api/identificar", json=IDENT_OK)
    assert r.status_code == 503 and r.json()["erro"] == "indisponivel"


# ---------------- chat ----------------
def test_chat_ok_devolve_situacao_resposta_fontes_e_restantes(ctx):
    r = chat(ctx)
    assert r.status_code == 200
    assert r.json() == {"situacao": "respondida", "resposta": "O Ryan concluiu o técnico em 2026.",
                        "fontes": [{"rotulo": "Formação", "url": "/sobre/"}], "restantes": 7}


def test_chat_ordem_dos_passos_e_registro(ctx):
    chat(ctx)
    assert ctx.banco.nomes() == ["autorizar_pergunta", "registrar_pergunta"]
    reg = ctx.banco.chamadas[1][1]["p"]
    assert reg["contato_id"] == 1 and reg["situacao"] == "respondida" and reg["tokens_entrada"] == 700
    assert reg["modelo"] == "gemini-3.5-flash-lite" and "ip" not in json.dumps(reg).lower()


@pytest.mark.parametrize("situacao", ["bloqueada_tema", "bloqueada_injecao", "saudacao", "sem_contexto", "sem_informacao",
                                      "fora_do_escopo", "saida_invalida", "erro_llm", "erro_interno"])
def test_registro_e_chamado_em_toda_situacao(ctx, situacao):
    ctx.resultado.situacao = situacao
    r = chat(ctx)
    assert r.status_code == 200 and r.json()["situacao"] == situacao and r.json()["fontes"] == []
    assert "registrar_pergunta" in ctx.banco.nomes()
    assert ctx.banco.chamadas[-1][1]["p"]["situacao"] == situacao


def test_falha_no_registro_nao_derruba_a_resposta(ctx):
    ctx.banco.falha.add("registrar_pergunta")
    assert chat(ctx).status_code == 200


def test_401_sem_token_nao_chama_nada(ctx):
    r = chat(ctx, token=None)
    assert r.status_code == 401 and r.json()["erro"] == "nao_identificado"
    assert ctx.banco.chamadas == [] and ctx.fluxo_chamado["n"] == 0


@pytest.mark.parametrize("token", ["curto", "A" * 44, "A" * 42 + "!"])
def test_401_token_mal_formado_nao_chama_o_banco(ctx, token):
    assert chat(ctx, token=token).status_code == 401 and ctx.banco.chamadas == []


def test_401_sessao_desconhecida_ou_vencida(ctx):
    ctx.banco.respostas["autorizar_pergunta"] = {"ok": False, "motivo": "nao_identificado"}
    r = chat(ctx)
    assert r.status_code == 401 and r.json()["erro"] == "nao_identificado" and ctx.fluxo_chamado["n"] == 0


@pytest.mark.parametrize("corpo", [{"pergunta": "", "idioma": "pt"}, {"pergunta": "a", "idioma": "pt"}, {"pergunta": "x" * 501, "idioma": "pt"},
                                   {"pergunta": "oi tudo bem", "idioma": "fr"}, {"idioma": "pt"}, {"pergunta": 5, "idioma": "pt"}])
def test_422_pergunta_ou_idioma_invalidos_antes_de_gastar_limite(ctx, corpo):
    r = chat(ctx, corpo)
    assert r.status_code == 422 and r.json()["erro"] == "campos_invalidos" and ctx.banco.chamadas == []


@pytest.mark.parametrize("motivo,mensagem_contem", [
    ("contato_dia", "limite de perguntas de hoje"), ("ip_minuto", "Muitas perguntas"),
    ("ip_dia", "limite de perguntas de hoje"), ("global_dia", "limite de uso de hoje")])
def test_429_cada_limite_tem_motivo_e_mensagem(ctx, motivo, mensagem_contem):
    ctx.banco.respostas["autorizar_pergunta"] = {"ok": False, "motivo": motivo}
    r = chat(ctx)
    assert r.status_code == 429 and r.json()["erro"] == "limite" and r.json()["motivo"] == motivo
    assert mensagem_contem in r.json()["mensagem"] and ctx.fluxo_chamado["n"] == 0


def test_503_com_banco_fora_nao_chama_o_gemini(ctx):
    ctx.banco.falha.add("autorizar_pergunta")
    r = chat(ctx)
    assert r.status_code == 503 and r.json()["erro"] == "indisponivel" and ctx.fluxo_chamado["n"] == 0


def test_mensagem_de_erro_segue_o_idioma_do_pedido(ctx):
    ctx.banco.respostas["autorizar_pergunta"] = {"ok": False, "motivo": "ip_minuto"}
    r = chat(ctx, {"pergunta": "Where does Ryan work?", "idioma": "en"})
    assert "Too many questions" in r.json()["mensagem"]


def test_pergunta_e_limpa_de_controle_e_espacos(ctx):
    chat(ctx, {"pergunta": "  O Ryan\n\n já   é\tformado?\x00 ", "idioma": "pt"})
    assert ctx.banco.chamadas[1][1]["p"]["pergunta"] == "O Ryan já é formado?"
    assert limpar_pergunta("a\x07b") == "a b"


# ---------------- aviso de cota (D32) ----------------
def test_aviso_de_cota_so_no_instante_em_que_cruza_80_por_cento(ctx):
    teto = config()["limites"]["global_dia"]; limiar = -(-teto * 80 // 100)
    for usadas, esperado in [(limiar - 1, 0), (limiar, 1), (limiar + 1, 0)]:
        ctx.avisos.clear()
        ctx.banco.respostas["autorizar_pergunta"] = {"ok": True, "contato_id": 1, "sessao_id": 1, "restantes": 5, "global_usadas": usadas}
        chat(ctx)
        assert [a for a in ctx.avisos if a[0] == "cota"].__len__() == esperado


# ---------------- tamanho do corpo ----------------
def test_413_corpo_maior_que_4kb(ctx):
    r = ctx.http.post("/api/identificar", content=b'{"nome": "' + b"x" * 5000 + b'"}', headers={"Content-Type": "application/json"})
    assert r.status_code == 413 and r.json()["erro"] == "corpo_grande"


def test_corpo_que_nao_e_json_vira_422(ctx):
    r = ctx.http.post("/api/chat", content=b"isso nao e json", headers={"Authorization": f"Bearer {TOKEN}"})
    assert r.status_code == 422 and r.json()["erro"] == "campos_invalidos"


# ---------------- manutenção ----------------
def test_manutencao_sem_segredo_da_401(ctx):
    assert ctx.http.get("/api/manutencao").status_code == 401
    assert ctx.http.get("/api/manutencao", headers={"Authorization": "Bearer errado"}).status_code == 401
    assert ctx.banco.chamadas == []


def test_manutencao_com_segredo_devolve_contagens(ctx):
    r = ctx.http.get("/api/manutencao", headers={"Authorization": "Bearer segredo-do-cron"})
    assert r.status_code == 200 and r.json() == {"ok": True, "sessoes_apagadas": 3, "contadores_apagados": 41, "contatos_apagados": 0}


def test_manutencao_sem_cron_secret_configurado_nunca_autoriza(ctx, monkeypatch):
    monkeypatch.delenv("CRON_SECRET", raising=False)
    monkeypatch.setattr(api, "variavel", lambda nome: None)
    assert ctx.http.get("/api/manutencao", headers={"Authorization": "Bearer "}).status_code == 401


# ---------------- erros gerais e CORS ----------------
def test_erro_inesperado_nao_vaza_detalhe(ctx, monkeypatch):
    def quebra(*a, **k): raise ZeroDivisionError("detalhe interno secreto")
    monkeypatch.setattr(api.fluxo, "responder", quebra)
    r = chat(ctx)
    assert r.status_code == 500 and r.json()["erro"] == "erro_interno" and "secreto" not in r.text and "Traceback" not in r.text


def test_rota_inexistente_e_metodo_errado_no_formato_combinado(ctx):
    assert ctx.http.get("/api/nada").json()["erro"] == "nao_encontrado"
    assert ctx.http.get("/api/chat").json()["erro"] == "metodo_nao_permitido"


def test_cors_permite_so_as_origens_configuradas(ctx):
    ok = ctx.http.options("/api/chat", headers={"Origin": "http://localhost:4321", "Access-Control-Request-Method": "POST",
                                                "Access-Control-Request-Headers": "authorization,content-type"})
    assert ok.status_code == 200 and ok.headers["access-control-allow-origin"] == "http://localhost:4321"
    assert ok.headers["access-control-max-age"] == "600" and "access-control-allow-credentials" not in ok.headers
    ruim = ctx.http.options("/api/chat", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in ruim.headers


# ---------------- identidade ----------------
def test_ip_vem_do_primeiro_x_forwarded_for():
    assert identidade.ip_do_pedido({"x-forwarded-for": "203.0.113.7, 10.0.0.1"}, "127.0.0.1") == "203.0.113.7"
    assert identidade.ip_do_pedido({}, "127.0.0.1") == "127.0.0.1"
    assert identidade.ip_do_pedido({}, None) == "desconhecido"


def test_resumo_do_ip_muda_por_dia_e_nao_devolve_o_ip(monkeypatch):
    monkeypatch.setenv("SAL_IP", "sal")
    a, b = identidade.resumo_do_ip("203.0.113.7", "2026-12-17"), identidade.resumo_do_ip("203.0.113.7", "2026-12-18")
    assert a != b and len(a) == 64 and "203" not in a
    assert identidade.resumo_do_ip("203.0.113.7", "2026-12-17") == a


def test_sem_sal_o_resumo_do_ip_falha_em_vez_de_usar_valor_fraco(monkeypatch):
    monkeypatch.delenv("SAL_IP", raising=False)
    monkeypatch.setattr(identidade, "variavel", lambda nome: None)
    with pytest.raises(RuntimeError):
        identidade.resumo_do_ip("1.2.3.4")


def test_token_e_resumo():
    t = identidade.gerar_token()
    assert identidade.token_bem_formado(t) and len(identidade.resumo_do_token(t)) == 64 and t != identidade.gerar_token()
