"""API do assistente (FastAPI). Contrato: docs/assistente-rag/03-contratos-api.md.

  GET  /api/saude         a API está de pé (não toca no banco nem no Gemini)
  POST /api/identificar   cria o contato e abre uma sessão (devolve o token)
  POST /api/chat          responde uma pergunta escrita
  GET  /api/manutencao    tarefa diária da Vercel (exige o CRON_SECRET)

Regras: erros SEMPRE no formato {"erro", "mensagem"}; nada de detalhe interno; corpo de até 4 KB; nenhum IP e nenhum
token guardados (só resumos); estado nenhum na memória (é "serverless"): contadores moram no banco.
"""

import hmac
import json
import logging
import math
import re
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, ValidationError, field_validator
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as HTTPExceptionStarlette

from assistente import aviso, banco, fluxo, identidade
from assistente.config import config, variavel
from assistente.regras import mensagem

log = logging.getLogger("assistente.api")
VERSAO_API = "1.0.0"
LIMITE_CORPO = 4096
_CONTROLE = re.compile(r"[\x00-\x1f\x7f<>]")   # controle e < > (HTML) são recusados
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------------------------------------------------------------------------------------------------------------
# Erros no formato combinado
# ---------------------------------------------------------------------------------------------------------------

class ErroApi(Exception):
    def __init__(self, status: int, codigo: str, chave: str | None = None, idioma: str = "pt", **extra):
        self.status, self.codigo, self.chave, self.idioma, self.extra = status, codigo, chave or codigo, idioma, extra


def _resposta_erro(status: int, codigo: str, chave: str, idioma: str = "pt", **extra) -> JSONResponse:
    return JSONResponse({"erro": codigo, "mensagem": mensagem(chave, idioma), **extra}, status_code=status)


app = FastAPI(title="Assistente do Ryan", version=VERSAO_API, docs_url=None, redoc_url=None, openapi_url=None)

_origens = [o.strip() for o in (variavel("ORIGENS_PERMITIDAS") or "http://localhost:4321").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=_origens, allow_methods=["GET", "POST", "OPTIONS"],
                   allow_headers=["Authorization", "Content-Type"], allow_credentials=False, max_age=600)


@app.exception_handler(ErroApi)
async def _erro_api(request: Request, e: ErroApi):
    return _resposta_erro(e.status, e.codigo, e.chave, e.idioma, **e.extra)


@app.exception_handler(HTTPExceptionStarlette)
async def _erro_http(request: Request, e: HTTPExceptionStarlette):
    codigo = {404: "nao_encontrado", 405: "metodo_nao_permitido"}.get(e.status_code, "erro")
    return _resposta_erro(e.status_code, codigo, codigo if codigo != "erro" else "erro")


@app.exception_handler(Exception)
async def _erro_inesperado(request: Request, e: Exception):
    log.error("erro inesperado: %s", type(e).__name__)          # só o tipo: nada de rastro nem de dados
    return _resposta_erro(500, "erro_interno", "erro")


# ---------------------------------------------------------------------------------------------------------------
# Ajudantes
# ---------------------------------------------------------------------------------------------------------------

async def _ler_json(request: Request) -> dict:
    """Lê o corpo com limite de 4 KB (mesmo sem Content-Length) e exige um objeto JSON."""
    cl = request.headers.get("content-length", "")
    if cl.isdigit() and int(cl) > LIMITE_CORPO:
        raise ErroApi(413, "corpo_grande")
    corpo = b""
    async for parte in request.stream():
        corpo += parte
        if len(corpo) > LIMITE_CORPO:
            raise ErroApi(413, "corpo_grande")
    try:
        dados = json.loads(corpo or b"null")
    except (ValueError, UnicodeDecodeError):
        raise ErroApi(422, "campos_invalidos") from None
    if not isinstance(dados, dict):
        raise ErroApi(422, "campos_invalidos")
    return dados


def _idioma(dados: dict) -> str:
    return dados.get("idioma") if dados.get("idioma") in ("pt", "en") else "pt"


def _chamar_banco(nome: str, parametros: dict):
    """Chama o banco; qualquer falha (inclusive chave ausente) vira ErroBanco, que a rota traduz em 503."""
    try:
        return banco.chamar(nome, parametros)
    except (banco.ErroBanco, SystemExit) as e:
        raise banco.ErroBanco(nome) from e


def _agora_utc() -> datetime:
    return datetime.now(timezone.utc)


def _iso(momento: datetime) -> str:
    return momento.strftime("%Y-%m-%dT%H:%M:%SZ")


def _bearer(request: Request) -> str | None:
    valor = request.headers.get("authorization", "")
    return valor[7:].strip() if valor.lower().startswith("bearer ") else None


def _ip(request: Request) -> str:
    return identidade.ip_do_pedido(request.headers, request.client.host if request.client else None)


# ---------------------------------------------------------------------------------------------------------------
# Validação de /api/identificar (regras da tabela do contrato)
# ---------------------------------------------------------------------------------------------------------------

# Respostas que significam "não tenho instituição/cargo". Ficam vazias (null) no banco.
_SEM_INSTITUICAO = re.compile(r"^(n[aã]o tenho|nenhuma?|none|n/?a|-+)$", re.IGNORECASE)


def _texto_curto(v: str) -> str:
    v = v.strip()
    if _CONTROLE.search(v):
        raise ValueError("formato")                     # quebra de linha ou caractere de controle
    if not 2 <= len(v) <= 80:
        raise ValueError("tamanho")
    return v


class Identificacao(BaseModel):
    model_config = ConfigDict(extra="ignore")
    nome: str
    empresa: str | None = None   # "instituição" no formulário (empresa, escola, faculdade). Opcional (D6).
    cargo: str | None = None     # opcional (D6)
    email: str
    idioma: str

    @field_validator("nome")
    @classmethod
    def _texto(cls, v: str) -> str:
        return _texto_curto(v)

    @field_validator("empresa", "cargo", mode="before")
    @classmethod
    def _opcional(cls, v):
        """Vazio, só espaços ou "não tenho" viram None. Se veio texto, vale a mesma regra do nome."""
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError("tipo")
        if not v.strip() or _SEM_INSTITUICAO.match(v.strip()):
            return None
        return _texto_curto(v)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if len(v) > 120:
            raise ValueError("tamanho")
        if not _EMAIL.match(v) or _CONTROLE.search(v):
            raise ValueError("formato")
        return v

    @field_validator("idioma")
    @classmethod
    def _idioma_ok(cls, v: str) -> str:
        if v not in ("pt", "en"):
            raise ValueError("formato")
        return v


def validar_identificacao(dados: dict) -> tuple[Identificacao | None, dict[str, str]]:
    """Devolve (contato limpo, {}) ou (None, {"campo": "motivo"}). Motivos: obrigatorio, tipo, tamanho, formato."""
    try:
        return Identificacao.model_validate(dados), {}
    except ValidationError as e:
        campos = {}
        for erro in e.errors():
            campo = str(erro["loc"][0]) if erro["loc"] else "corpo"
            if erro["type"] == "missing":
                campos[campo] = "obrigatorio"
            elif erro["type"].startswith("value_error"):
                campos[campo] = str(erro["ctx"]["error"])
            else:
                campos[campo] = "tipo"
        return None, campos


def limpar_pergunta(texto: str) -> str:
    """Tira caracteres de controle e espaços repetidos."""
    return " ".join(_CONTROLE.sub(" ", texto).split())


# ---------------------------------------------------------------------------------------------------------------
# Rotas
# ---------------------------------------------------------------------------------------------------------------

@app.get("/api/saude")
async def saude():
    return {"ok": True, "versao": VERSAO_API}


@app.post("/api/identificar")
async def identificar(request: Request):
    dados = await _ler_json(request)
    idioma = _idioma(dados)
    contato, campos = validar_identificacao(dados)
    if campos:
        raise ErroApi(422, "campos_invalidos", idioma=idioma, campos=campos)
    if dados.get("consentimento") is not True or dados.get("versao_aviso") not in config()["aviso"]["versoes_aceitas"]:
        raise ErroApi(422, "sem_consentimento", idioma=idioma)

    lim = config()["limites"]
    expira = _iso(_agora_utc() + timedelta(days=lim["token_dias"]))
    if str(dados.get("site") or "").strip():           # campo-isca: robô acha que deu certo, nada é gravado
        return {"token": identidade.gerar_token(), "expira_em": expira}

    token = identidade.gerar_token()
    try:
        resultado = await run_in_threadpool(_chamar_banco, "identificar", {
            "p_nome": contato.nome, "p_empresa": contato.empresa, "p_cargo": contato.cargo, "p_email": contato.email,
            "p_idioma": contato.idioma, "p_versao_aviso": dados["versao_aviso"],
            "p_token_hash": identidade.resumo_do_token(token), "p_ip_hash": identidade.resumo_do_ip(_ip(request)),
            "p_validade_dias": lim["token_dias"], "p_max_ip_dia": lim["identificacao_ip_dia"],
            "p_max_global_dia": lim["identificacao_global_dia"]})
    except (banco.ErroBanco, RuntimeError):
        raise ErroApi(503, "indisponivel", idioma=idioma) from None
    if not resultado.get("ok"):
        chave = "limite_global" if resultado.get("motivo") == "global_dia" else "limite_identificacao"
        raise ErroApi(429, "limite", chave, idioma, motivo=resultado.get("motivo"))

    await run_in_threadpool(aviso.avisar_identificacao, contato.nome, contato.empresa, contato.cargo,
                            contato.email, contato.idioma, bool(resultado.get("novo")))
    return {"token": token, "expira_em": expira}


_MOTIVO_PARA_MENSAGEM = {"contato_dia": "limite_contato", "ip_dia": "limite_contato", "ip_minuto": "limite_ritmo",
                         "global_dia": "limite_global"}


@app.post("/api/chat")
async def chat(request: Request):
    # 2) token presente e bem formado
    token = _bearer(request)
    if not identidade.token_bem_formado(token):
        raise ErroApi(401, "nao_identificado")
    # 3) corpo válido
    dados = await _ler_json(request)
    idioma = _idioma(dados)
    pergunta = limpar_pergunta(dados["pergunta"]) if isinstance(dados.get("pergunta"), str) else ""
    if not 2 <= len(pergunta) <= config()["limites"]["pergunta_max"] or dados.get("idioma") not in ("pt", "en"):
        raise ErroApi(422, "campos_invalidos", idioma=idioma)
    # 4) sessão válida e limites, numa chamada só
    lim = config()["limites"]
    try:
        auth = await run_in_threadpool(_chamar_banco, "autorizar_pergunta", {
            "p_token_hash": identidade.resumo_do_token(token), "p_ip_hash": identidade.resumo_do_ip(_ip(request)),
            "p_max_contato_dia": lim["contato_dia"], "p_max_ip_min": lim["ip_minuto"],
            "p_max_ip_dia": lim["ip_dia"], "p_max_global_dia": lim["global_dia"]})
    except (banco.ErroBanco, RuntimeError):
        raise ErroApi(503, "indisponivel", idioma=idioma) from None
    if not auth.get("ok"):
        if auth.get("motivo") == "nao_identificado":
            raise ErroApi(401, "nao_identificado", idioma=idioma)
        raise ErroApi(429, "limite", _MOTIVO_PARA_MENSAGEM.get(auth.get("motivo"), "limite_global"), idioma,
                      motivo=auth.get("motivo"))
    # aviso de cota (D32): no instante em que o uso do dia cruza a porcentagem do teto
    pct = lim["aviso_global_pct"]
    if auth.get("global_usadas") == math.ceil(lim["global_dia"] * pct / 100):
        await run_in_threadpool(aviso.avisar_cota, auth["global_usadas"], lim["global_dia"], pct)

    # 5 a 14) o fluxo completo (nenhuma exceção escapa dele)
    r = await run_in_threadpool(fluxo.responder, pergunta, idioma)
    # 15) registro (sempre; falha no registro não derruba a resposta)
    try:
        await run_in_threadpool(_chamar_banco, "registrar_pergunta", {"p": {
            "contato_id": auth["contato_id"], "sessao_id": auth["sessao_id"], "idioma": r.idioma, "pergunta": pergunta,
            "situacao": r.situacao, "resposta": r.resposta, "fontes": r.fontes_exibidas, "trechos": r.trechos,
            "similaridade_max": r.semelhanca_max, "ms_total": r.ms, "ms_embedding": r.ms_embedding,
            "ms_busca": r.ms_busca, "ms_llm": r.ms_llm, "tokens_entrada": r.tokens_entrada,
            "tokens_saida": r.tokens_saida, "modelo": r.modelo, "versao_regras": r.versao_regras}})
    except banco.ErroBanco:
        log.warning("registro da pergunta falhou")
    return {"situacao": r.situacao, "resposta": r.resposta,
            "fontes": r.fontes_exibidas if r.situacao == "respondida" else [], "restantes": auth.get("restantes", 0)}


@app.get("/api/manutencao")
async def manutencao(request: Request):
    segredo = variavel("CRON_SECRET")
    enviado = _bearer(request) or ""
    if not segredo or not hmac.compare_digest(enviado.encode(), segredo.encode()):
        raise ErroApi(401, "nao_identificado")
    try:
        contagens = await run_in_threadpool(_chamar_banco, "manutencao", {})
    except banco.ErroBanco:
        raise ErroApi(503, "indisponivel") from None
    return {"ok": True, **(contagens or {})}
