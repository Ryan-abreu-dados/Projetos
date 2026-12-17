"""Cliente do Supabase: chama as FUNÇÕES SQL por HTTPS (POST /rest/v1/rpc/<nome>). Nunca lê tabela direto.

Conferido na documentação do Supabase (17/12/2026), página de API keys:
- a chave secreta (sb_secret_...) vai no cabeçalho `apikey`, NÃO em `Authorization: Bearer`
  (as chaves novas não são JWT);
- ela vale como o papel `service_role` e ignora o RLS, mas as permissões (grants) valem: por isso o
  SQL 005 dá `execute` nas funções só para o service_role.
A chave secreta só pode existir na API e no comando de indexação. Nunca no navegador, nunca no git.
"""

import httpx

from assistente.config import config, variavel


class ErroBanco(Exception):
    """Falha ao falar com o Supabase. A mensagem nunca traz a chave."""


def _endereco() -> str:
    return (variavel("SUPABASE_URL") or config()["banco"]["url"]).rstrip("/")


def _chave() -> str:
    chave = variavel("SUPABASE_SECRET_KEY")
    if not chave:
        raise SystemExit(
            "Falta a chave secreta do Supabase. Cadastre a variável SUPABASE_SECRET_KEY nas configurações do "
            "ambiente (ou no .env). Ela fica em Settings > API Keys, no painel do Supabase. Nunca cole no chat."
        )
    return chave


def chamar(nome: str, parametros: dict | None = None, tempo_s: float | None = None,
           cliente: httpx.Client | None = None):
    """Chama uma função SQL e devolve o JSON da resposta."""
    tempo_s = config()["banco"]["tempo_max_s"] if tempo_s is None else tempo_s
    url = f"{_endereco()}/rest/v1/rpc/{nome}"
    cabecalhos = {"apikey": _chave(), "Content-Type": "application/json"}
    for tentativa in (1, 2):          # uma nova tentativa em erro de rede ou de servidor (5xx)
        try:
            if cliente is not None:
                r = cliente.post(url, json=parametros or {}, headers=cabecalhos, timeout=tempo_s)
            else:
                r = httpx.post(url, json=parametros or {}, headers=cabecalhos, timeout=tempo_s)
        except httpx.HTTPError as erro:
            if tentativa == 1:
                continue
            raise ErroBanco(f"{nome}: {type(erro).__name__}") from None
        if r.status_code >= 500 and tentativa == 1:
            continue
        break
    if r.status_code >= 400:
        try:
            detalhe = r.json().get("message", "")
        except ValueError:
            detalhe = ""
        raise ErroBanco(f"{nome}: HTTP {r.status_code} {detalhe}".strip())
    return r.json() if r.content else None


# Uma função Python para cada função SQL (docs/assistente-rag/04-banco-de-dados.md)

def listar_documentos(**kw) -> list[dict]:
    return chamar("listar_documentos", **kw) or []


def substituir_documento(documento: dict, trechos: list[dict], **kw) -> int:
    return chamar("substituir_documento", {"p_doc": documento, "p_trechos": trechos},
                  tempo_s=kw.pop("tempo_s", config()["banco"]["tempo_indexar_s"]), **kw)


def remover_documentos(ids: list[str], **kw) -> int:
    return chamar("remover_documentos", {"p_ids": ids}, **kw)


def buscar_trechos_vetor(embedding: list[float], idioma: str, limite: int = 5, **kw) -> list[dict]:
    return chamar("buscar_trechos_vetor", {"p_embedding": embedding, "p_idioma": idioma, "p_limite": limite}, **kw) or []


def buscar_trechos_hibrido(embedding: list[float], consulta: str, idioma: str, limite: int = 5,
                           candidatos: int = 20, k: int = 60, funcao: str = "buscar_trechos_hibrido", **kw) -> list[dict]:
    """`funcao` troca a variação medida na Parte 5 (ex.: "buscar_trechos_hibrido_e", com "E" em vez de "OU")."""
    return chamar(funcao, {
        "p_embedding": embedding, "p_consulta": consulta, "p_idioma": idioma,
        "p_limite": limite, "p_candidatos": candidatos, "p_k": k}, **kw) or []
