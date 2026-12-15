"""Índice local: um vetor (embedding) para cada trecho da base, gravado em indice_local.json.

O arquivo NÃO vai para o git (contém os trechos privados): está no .gitignore.
"""

import hashlib
import json
import time

from assistente.base import ler_base
from assistente.chunking import dividir_por_secao
from assistente.config import RAIZ, config
from assistente.gemini import embed_documento, formatar_documento

ARQUIVO = RAIZ / "indice_local.json"


def hash_trecho(titulo: str, secao: str, texto: str) -> str:
    """Muda se o texto, o modelo ou a dimensão mudarem. Assim o vetor só é refeito quando precisa."""
    cfg = config()["modelos"]
    base = f"{formatar_documento(titulo, secao, texto)}|{cfg['embedding']}|{cfg['dimensoes']}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def carregar() -> list[dict]:
    """Lê o índice. Cada item: documento_id, idioma, ordem, secao, titulo_documento, rotulo_fonte, texto, hash, vetor."""
    if not ARQUIVO.exists():
        raise SystemExit("Falta o índice. Rode primeiro:  uv run python -m assistente indexar-local")
    return json.loads(ARQUIVO.read_text(encoding="utf-8"))


def do_idioma(indice: list[dict], idioma: str) -> list[dict]:
    return [t for t in indice if t["idioma"] == idioma]


def gerar(cliente=None, pausa_s: float | None = None) -> dict:
    """Gera o vetor de cada trecho, reaproveitando os que não mudaram. Devolve um resumo."""
    pausa_s = config()["avaliacao"]["pausa_embedding_s"] if pausa_s is None else pausa_s
    antigos = {t["hash"]: t["vetor"] for t in json.loads(ARQUIVO.read_text(encoding="utf-8"))} if ARQUIVO.exists() else {}
    novos, refeitos, reaproveitados = [], 0, 0
    for doc in ler_base():
        for t in dividir_por_secao(doc):
            h = hash_trecho(doc.titulo, t.secao, t.texto)
            if h in antigos:
                vetor = antigos[h]
                reaproveitados += 1
            else:
                if refeitos:
                    time.sleep(pausa_s)
                vetor = embed_documento(doc.titulo, t.secao, t.texto, cliente)
                refeitos += 1
            novos.append({
                "documento_id": doc.id, "idioma": doc.idioma, "ordem": t.ordem, "secao": t.secao,
                "titulo_documento": doc.titulo, "rotulo_fonte": doc.rotulo_fonte, "texto": t.texto,
                "hash": h, "vetor": vetor,
            })
    ARQUIVO.write_text(json.dumps(novos, ensure_ascii=False), encoding="utf-8")
    return {"trechos": len(novos), "refeitos": refeitos, "reaproveitados": reaproveitados}
