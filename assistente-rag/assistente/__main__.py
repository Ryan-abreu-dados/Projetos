"""Comandos:  uv run python -m assistente <comando>

  listar-trechos   mostra os trechos da base, com documento, seção e tamanho
  perguntar "..." [--modo contexto-completo|busca-local] [--idioma pt|en]
                   faz uma pergunta ao Gemini e mostra situação, resposta, fontes e tokens
  avaliar [--modo contexto-completo|busca-local|busca-banco|rag] [--so <tipo>]
                   roda avaliacao/perguntas.yaml e grava o resultado em resultados/
  indexar-local    gera o vetor (embedding) de cada trecho e grava indice_local.json
  indexar [--conferir]
                   leva a base ao Supabase (só o que mudou); --conferir só mostra o que mudaria
  buscar-banco "..." [--idioma pt|en] [--hibrido]
                   a mesma busca, mas feita pelas funções SQL no Supabase (Parte 5)
  buscar "..." [--idioma pt|en]
                   mostra os 5 trechos mais parecidos com a pergunta, com a semelhança de cada um
"""

import argparse
import sys

from assistente.base import ler_base
from assistente.chunking import dividir_por_secao

MINIMO_CARACTERES = 40


def listar_trechos() -> None:
    total = 0
    for doc in ler_base():
        marca = " (privado)" if doc.privado else ""
        print(f"\n{doc.id}{marca} · {doc.titulo}")
        for t in dividir_por_secao(doc):
            total += 1
            aviso = "  ⚠ trecho curto" if len(t.texto) < MINIMO_CARACTERES else ""
            inicio = t.texto[:70].replace("\n", " ")
            print(f"  {t.ordem:>2}. {t.secao} [{len(t.texto)} car.]{aviso}\n      {inicio}...")
    print(f"\nTotal: {total} trechos")


def perguntar(args: list[str]) -> None:
    from assistente.responder import MODOS, responder

    leitor = argparse.ArgumentParser(prog="python -m assistente perguntar")
    leitor.add_argument("pergunta")
    leitor.add_argument("--modo", choices=MODOS + ("rag",), default="contexto-completo")
    leitor.add_argument("--idioma", choices=("pt", "en"), default="pt")
    a = leitor.parse_args(args)

    if a.modo == "rag":
        from assistente import fluxo
        r = fluxo.responder(a.pergunta, a.idioma)
    else:
        r = responder(a.pergunta, a.idioma, a.modo)
    print(f"Situação: {r.situacao}" + (f"  ({r.erro})" if r.erro else "") + (f"  [{r.motivo}]" if getattr(r, "motivo", "") else ""))
    print(f"Resposta: {r.resposta or '—'}")
    print("Fontes:   " + (", ".join(f"{f.id} {f.rotulo}" for f in r.fontes) or "—"))
    if getattr(r, "fontes_exibidas", None):
        print("Mostradas ao visitante: " + ", ".join(f"{f['rotulo']}" + (f" ({f['url']})" if f.get("url") else "") for f in r.fontes_exibidas))
    if r.fontes_desconhecidas:
        print(f"          ids citados que não existem: {', '.join(r.fontes_desconhecidas)}")
    print(f"Tokens:   {r.tokens_entrada} de entrada, {r.tokens_saida} de saída "
          f"({r.trechos_enviados} trechos enviados)")
    print(f"Tempo:    {r.ms} ms")


def avaliar(args: list[str]) -> None:
    from assistente.avaliacao import TIPOS, avaliar as rodar
    from assistente.responder import MODOS_AVALIACAO

    leitor = argparse.ArgumentParser(prog="python -m assistente avaliar")
    leitor.add_argument("--modo", choices=MODOS_AVALIACAO, default="contexto-completo")
    leitor.add_argument("--so", choices=list(TIPOS), help="roda só um tipo de pergunta")
    a = leitor.parse_args(args)
    print(f"\nResultado em {rodar(a.modo, a.so)}")


def indexar_local(args: list[str]) -> None:
    from assistente import indice_local

    print("Gerando os vetores (um pedido por trecho novo)...")
    r = indice_local.gerar()
    print(f"{r['trechos']} trechos: {r['refeitos']} refeitos, {r['reaproveitados']} reaproveitados.")
    print(f"Gravado em {indice_local.ARQUIVO.name} (fora do git).")


def buscar_cmd(args: list[str]) -> None:
    from assistente import busca_local, indice_local
    from assistente.config import config
    from assistente.gemini import embed_pergunta

    leitor = argparse.ArgumentParser(prog="python -m assistente buscar")
    leitor.add_argument("pergunta")
    leitor.add_argument("--idioma", choices=("pt", "en"), default="pt")
    a = leitor.parse_args(args)

    indice = indice_local.do_idioma(indice_local.carregar(), a.idioma)
    achados = busca_local.buscar(embed_pergunta(a.pergunta), indice, k=config()["busca"]["trechos"])
    print(f"Pergunta: {a.pergunta}\n")
    for n, (semelhanca, t) in enumerate(achados, start=1):
        inicio = t["texto"][:90].replace("\n", " ")
        print(f"{n}. [{semelhanca:.3f}] {t['rotulo_fonte']} — {t['secao']}\n      {inicio}...")


def indexar_cmd(args: list[str]) -> None:
    from assistente import indexacao

    leitor = argparse.ArgumentParser(prog="python -m assistente indexar")
    leitor.add_argument("--conferir", action="store_true", help="só mostra o que mudaria")
    a = leitor.parse_args(args)
    indexacao.imprimir(indexacao.indexar(somente_conferir=a.conferir))


def buscar_banco_cmd(args: list[str]) -> None:
    from assistente import banco
    from assistente.config import config
    from assistente.gemini import embed_pergunta

    leitor = argparse.ArgumentParser(prog="python -m assistente buscar-banco")
    leitor.add_argument("pergunta")
    leitor.add_argument("--idioma", choices=("pt", "en"), default="pt")
    leitor.add_argument("--hibrido", action="store_true", help="vetor + texto (buscar_trechos_hibrido)")
    a = leitor.parse_args(args)

    k = config()["busca"]["trechos"]
    vetor = embed_pergunta(a.pergunta)
    try:
        if a.hibrido:
            b = config()["busca"]
            achados = banco.buscar_trechos_hibrido(vetor, a.pergunta, a.idioma, k, b["candidatos"], b["rrf_k"])
        else:
            achados = banco.buscar_trechos_vetor(vetor, a.idioma, k)
    except banco.ErroBanco as erro:
        print(f"O banco devolveu erro: {erro}")
        return
    print(f"Pergunta: {a.pergunta}  ({'híbrida' if a.hibrido else 'só vetor'})\n")
    for n, t in enumerate(achados, start=1):
        extra = f"  [vetor #{t.get('pos_vetor')}, texto #{t.get('pos_texto')}, score {t.get('score'):.4f}]" if a.hibrido else ""
        print(f"{n}. [{t['similaridade']:.3f}] {t['rotulo_fonte']} — {t['secao']}{extra}\n      {t['texto'][:90]!r}...")


def main() -> None:
    comandos = {
        "listar-trechos": lambda _: listar_trechos(),
        "perguntar": perguntar,
        "avaliar": avaliar,
        "indexar-local": indexar_local,
        "indexar": indexar_cmd,
        "buscar-banco": buscar_banco_cmd,
        "buscar": buscar_cmd,
    }
    if len(sys.argv) < 2 or sys.argv[1] not in comandos:
        print(__doc__)
        sys.exit(1)
    comandos[sys.argv[1]](sys.argv[2:])


if __name__ == "__main__":
    main()
