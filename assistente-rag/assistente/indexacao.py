"""Indexação: leva a base de conhecimento ao Supabase, enviando só o que mudou.

  uv run python -m assistente indexar            # envia o que mudou
  uv run python -m assistente indexar --conferir # só mostra o que mudaria

Rodar duas vezes seguidas não muda nada na segunda (o resumo diz "0 novos, 0 alterados").
"""

import hashlib
import json
import time

from assistente import banco, indice_local
from assistente.base import Documento, ler_base
from assistente.chunking import dividir_por_secao
from assistente.config import config
from assistente.gemini import embed_documento

VERSAO_CHUNKING = "1"   # mude se a regra de corte em trechos mudar: tudo é refeito


def hash_documento(doc: Documento) -> str:
    """Muda se o conteúdo, os dados do cabeçalho, o modelo, a dimensão ou a regra de corte mudarem."""
    cfg = config()["modelos"]
    partes = [doc.corpo, doc.titulo, doc.rotulo_fonte, doc.fonte, doc.url or "", doc.idioma, str(doc.privado),
              cfg["embedding"], str(cfg["dimensoes"]), VERSAO_CHUNKING]
    return hashlib.sha256("\x1f".join(partes).encode("utf-8")).hexdigest()


def _vetores_locais() -> dict[str, list[float]]:
    """Vetores já gerados na Parte 4 (indice_local.json), para não pagar o embedding duas vezes."""
    if not indice_local.ARQUIVO.exists():
        return {}
    return {t["hash"]: t["vetor"] for t in json.loads(indice_local.ARQUIVO.read_text(encoding="utf-8"))}


def comparar(docs: list[Documento], remoto: list[dict]) -> dict:
    """Separa os documentos em novos, alterados, iguais e removidos, comparando os hashes."""
    no_banco = {d["id"]: d["hash"] for d in remoto}
    novos, alterados, iguais = [], [], []
    for d in docs:
        h = hash_documento(d)
        if d.id not in no_banco:
            novos.append(d)
        elif no_banco[d.id] != h:
            alterados.append(d)
        else:
            iguais.append(d)
    removidos = sorted(set(no_banco) - {d.id for d in docs})
    return {"novos": novos, "alterados": alterados, "iguais": iguais, "removidos": removidos}


def indexar(somente_conferir: bool = False, embed=embed_documento, pausa_s: float | None = None,
            docs: list[Documento] | None = None) -> dict:
    pausa_s = config()["avaliacao"]["pausa_embedding_s"] if pausa_s is None else pausa_s
    docs = ler_base() if docs is None else docs
    plano = comparar(docs, banco.listar_documentos())
    resumo = {k: len(v) for k, v in plano.items()}
    resumo["conferir"] = somente_conferir
    if somente_conferir:
        return resumo

    locais = _vetores_locais()
    pedidos = 0
    for doc in plano["novos"] + plano["alterados"]:
        trechos = []
        for t in dividir_por_secao(doc):
            vetor = locais.get(indice_local.hash_trecho(doc.titulo, t.secao, t.texto))
            if vetor is None:
                if pedidos:
                    time.sleep(pausa_s)
                vetor = embed(doc.titulo, t.secao, t.texto)
                pedidos += 1
            trechos.append({"ordem": t.ordem, "secao": t.secao, "texto": t.texto, "embedding": vetor})
        banco.substituir_documento({
            "id": doc.id, "idioma": doc.idioma, "fonte": doc.fonte, "titulo": doc.titulo,
            "rotulo_fonte": doc.rotulo_fonte, "url": doc.url, "privado": doc.privado,
            "hash": hash_documento(doc)}, trechos)
    if plano["removidos"]:
        banco.remover_documentos(plano["removidos"])
    resumo["embeddings_novos"] = pedidos
    return resumo


def imprimir(resumo: dict) -> None:
    quando = "Mudaria" if resumo["conferir"] else "Feito"
    print(f"{quando}: {resumo['novos']} novos, {resumo['alterados']} alterados, "
          f"{resumo['removidos']} removidos, {resumo['iguais']} sem mudança.")
    if not resumo["conferir"] and "embeddings_novos" in resumo:
        print(f"Embeddings gerados agora: {resumo['embeddings_novos']} (o resto veio do índice local).")
