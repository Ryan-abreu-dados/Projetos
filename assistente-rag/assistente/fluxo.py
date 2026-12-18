"""O fluxo completo de uma pergunta escrita (passos 5 a 14 de docs/assistente-rag/02-arquitetura.md).

    responder("Ele fala inglês?", "pt")  ->  Resultado

Regras deste arquivo:
- NENHUMA exceção escapa: todo erro vira uma situação (erro_llm, erro_interno...).
- Na dúvida, FECHAR: qualquer falha dá uma mensagem fixa com o contato do Ryan. O modelo nunca responde sem
  contexto e nunca tem a última palavra sobre "sei" ou "não sei".
- Perguntas barradas pelos filtros (passos 6 a 8) e as sem contexto (passo 11) NÃO chamam o Gemini.
- As dependências (embedding, busca, geração) são passadas como parâmetro para os testes não usarem a rede.
"""

import time

from assistente import banco, filtros
from assistente.chunking import Trecho
from assistente.config import config
from assistente.gemini import embed_pergunta, gerar_resposta
from assistente.idioma import detectar_idioma
from assistente.prompt import INSTRUCOES, montar_entrada, numerar
from assistente.regras import mensagem
from assistente.responder import Resultado
from assistente.saida import conferir_saida


def _ms(inicio: float) -> int:
    return round((time.perf_counter() - inicio) * 1000)


def _fontes_exibidas(citadas, linhas: list[dict]) -> list[dict]:
    """Rótulo e link montados pelo CÓDIGO a partir dos trechos citados. O modelo nunca escreve a fonte."""
    urls = {l["documento_id"]: l.get("url") for l in linhas}
    vistas, saida = set(), []
    for t in citadas:
        rotulo = t.rotulo.split(" — ")[0]
        chave = (rotulo, urls.get(t.trecho.documento_id))
        if chave not in vistas:
            vistas.add(chave)
            saida.append({"rotulo": rotulo, "url": urls.get(t.trecho.documento_id)})
    return saida


def responder(pergunta: str, idioma_pagina: str = "pt", *, embed=embed_pergunta,
              buscar=banco.buscar_trechos_vetor, gerar=gerar_resposta) -> Resultado:
    inicio = time.perf_counter()
    cfg = config()
    base = Resultado(pergunta=pergunta, idioma=idioma_pagina, situacao="erro_interno", resposta="",
                     modelo=cfg["modelos"]["resposta"], versao_regras=cfg["versao_regras"])
    try:
        return _fluxo(base, pergunta, idioma_pagina, embed, buscar, gerar, inicio)
    except Exception as erro:                       # nenhuma exceção escapa
        base.situacao = "erro_interno"
        base.resposta = mensagem("erro", base.idioma)
        base.erro = type(erro).__name__
        base.ms = _ms(inicio)
        return base


def _fechar(r: Resultado, situacao: str, texto: str, inicio: float, **extra) -> Resultado:
    r.situacao, r.resposta, r.ms = situacao, texto, _ms(inicio)
    for k, v in extra.items():
        setattr(r, k, v)
    return r


def _fluxo(r: Resultado, pergunta: str, idioma_pagina: str, embed, buscar, gerar, inicio: float) -> Resultado:
    cfg = config()
    # 5) idioma da pergunta (empate: o da página)
    r.idioma = idioma = detectar_idioma(pergunta, idioma_pagina)
    # 6) saudação pura
    if filtros.e_saudacao(pergunta):
        return _fechar(r, "saudacao", mensagem("saudacao", idioma), inicio)
    # 7) tentativa de mudar as instruções (mesma resposta de fora do escopo: não dizer que detectou)
    if filtros.e_injecao(pergunta):
        return _fechar(r, "bloqueada_injecao", mensagem("fora_do_escopo", idioma), inicio)
    # 8) tema bloqueado
    tema = filtros.tema_bloqueado(pergunta)
    if tema:
        return _fechar(r, "bloqueada_tema", mensagem(filtros.chave_da_mensagem_do_tema(tema), idioma), inicio, motivo=tema)
    # 9) embedding da pergunta
    t0 = time.perf_counter()
    try:
        vetor = embed(pergunta)
    except Exception as erro:
        r.ms_embedding = _ms(t0)
        return _fechar(r, "erro_llm", mensagem("indisponivel", idioma), inicio, erro=f"embedding: {type(erro).__name__}")
    r.ms_embedding = _ms(t0)
    # 10) busca por vetor, 5 trechos (D21)
    t0 = time.perf_counter()
    try:
        linhas = buscar(vetor, idioma, cfg["busca"]["trechos"])
    except Exception as erro:
        r.ms_busca = _ms(t0)
        return _fechar(r, "erro_interno", mensagem("indisponivel", idioma), inicio, erro=f"busca: {type(erro).__name__}")
    r.ms_busca = _ms(t0)
    r.trechos = [{"id": l.get("id"), "documento_id": l["documento_id"], "similaridade": round(float(l["similaridade"]), 4),
                  "posicao": n} for n, l in enumerate(linhas, start=1)]
    r.semelhanca_max = r.trechos[0]["similaridade"] if r.trechos else None
    r.trechos_enviados = len(linhas)
    # 11) nada parecido na base: nem chama o Gemini
    if not linhas or r.semelhanca_max < cfg["busca"]["limiar_similaridade"]:
        return _fechar(r, "sem_contexto", mensagem("sem_informacao", idioma), inicio)
    # 12) geração com saída estruturada
    trechos = [Trecho(l["documento_id"], n, l["secao"], l["texto"], l["rotulo_fonte"]) for n, l in enumerate(linhas, start=1)]
    enviados = numerar(trechos, {l["documento_id"]: l["rotulo_fonte"] for l in linhas})
    # O modelo às vezes escreve o JSON com acentos em código (\\u00E3) e erra o código ("Ciãncia"). Se a conferência
    # reprovar por isso (JSON quebrado ou nome sem origem), tenta UMA segunda vez. Se falhar de novo, fecha.
    entrada = montar_entrada(enviados, pergunta)
    for tentativa in (1, 2):
        t0 = time.perf_counter()
        try:
            modelo = gerar(INSTRUCOES, entrada)
        except Exception as erro:
            r.ms_llm += _ms(t0)
            codigo = getattr(erro, "status_code", None)
            return _fechar(r, "erro_llm", mensagem("indisponivel", idioma), inicio,
                           erro=f"geracao: {type(erro).__name__}" + (f" (HTTP {codigo})" if codigo else ""))
        r.ms_llm += _ms(t0)
        r.tokens_entrada += modelo.tokens_entrada
        r.tokens_saida += modelo.tokens_saida
        r.modelo = getattr(modelo, "modelo_usado", "") or r.modelo
        # 13) conferência da saída
        conferida = conferir_saida(modelo.bruto, enviados, pergunta, idioma)
        if tentativa == 1 and conferida.motivo.split(":")[0] in ("json_invalido", "sem_origem"):
            continue
        break
    r.fontes = conferida.fontes
    r.fontes_exibidas = _fontes_exibidas(conferida.fontes, linhas) if conferida.situacao == "respondida" else []
    # 14) tudo certo: resposta do modelo + fontes
    return _fechar(r, conferida.situacao, conferida.resposta, inicio, motivo=conferida.motivo)
