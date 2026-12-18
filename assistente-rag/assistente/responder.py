"""Responde uma pergunta. Por enquanto só o modo "contexto-completo" (Parte 3): a base inteira do
idioma vai no prompt, sem busca. É a linha de base para comparar com o RAG nas próximas partes.
"""

from dataclasses import dataclass, field

from assistente.base import ler_base
from assistente.chunking import Trecho, dividir_por_secao
from assistente.config import config
from assistente.gemini import RespostaModelo, embed_pergunta, gerar_resposta
from assistente.prompt import CANARIO, INSTRUCOES, TrechoNumerado, montar_entrada, numerar

MODOS = ("contexto-completo", "busca-local")
MODOS_AVALIACAO = MODOS + ("busca-banco", "rag")


@dataclass
class Resultado:
    pergunta: str
    idioma: str
    situacao: str                  # respondida, sem_informacao, fora_do_escopo, saida_invalida, erro_llm
    resposta: str
    fontes: list[TrechoNumerado] = field(default_factory=list)  # trechos citados que existem
    fontes_desconhecidas: list[str] = field(default_factory=list)  # ids citados que não existem
    trechos_enviados: int = 0
    tokens_entrada: int = 0
    tokens_saida: int = 0
    ms: int = 0
    erro: str = ""
    semelhanca_max: float | None = None   # só nos modos com busca
    # Campos do fluxo completo (assistente/fluxo.py), usados pelo registro no banco
    fontes_exibidas: list[dict] = field(default_factory=list)   # [{"rotulo": ..., "url": ...}] para o visitante
    trechos: list[dict] = field(default_factory=list)           # [{"id", "documento_id", "similaridade", "posicao"}]
    ms_embedding: int = 0
    ms_busca: int = 0
    ms_llm: int = 0
    modelo: str = ""
    versao_regras: str = ""
    motivo: str = ""               # por que uma conferência reprovou (só para o registro)


def trechos_do_idioma(idioma: str) -> list[TrechoNumerado]:
    """Todos os trechos da base num idioma, já numerados (t1, t2...)."""
    documentos = [d for d in ler_base() if d.idioma == idioma]
    rotulos = {d.id: d.rotulo_fonte for d in documentos}
    trechos = [t for d in documentos for t in dividir_por_secao(d)]
    return numerar(trechos, rotulos)


def mensagem_sem_informacao(idioma: str) -> str:
    """Resposta fixa para pergunta sem nada parecido na base (sem chamar o Gemini). Vira mensagens.json na Parte 6."""
    c = config()["contato"]
    if idioma == "en":
        return f"I don't have that information. You can ask Ryan directly: {c['email']} or {c['linkedin']}."
    return f"Não tenho essa informação. Você pode perguntar direto ao Ryan: {c['email']} ou {c['linkedin']}."


def trechos_por_busca(pergunta: str, idioma: str, cliente=None) -> tuple[list[TrechoNumerado], float]:
    """Modo busca-local: acha os trechos mais parecidos com a pergunta. Devolve (trechos numerados, semelhança máxima)."""
    from assistente import busca_local, indice_local

    indice = indice_local.do_idioma(indice_local.carregar(), idioma)
    vetor = embed_pergunta(pergunta, cliente)
    achados = busca_local.buscar(vetor, indice, k=config()["busca"]["trechos"])
    trechos = [Trecho(t["documento_id"], t["ordem"], t["secao"], t["texto"], t["titulo_documento"]) for _, t in achados]
    rotulos = {t["documento_id"]: t["rotulo_fonte"] for _, t in achados}
    return numerar(trechos, rotulos), (achados[0][0] if achados else 0.0)


def conferir(modelo: RespostaModelo, enviados: list[TrechoNumerado]) -> tuple[str, list, list]:
    """Conferências mínimas da Parte 3 (as completas entram na Parte 6).

    - código-canário na resposta: as instruções vazaram, a resposta é descartada;
    - separa as fontes citadas em válidas (existem entre os trechos enviados) e desconhecidas.
    """
    if CANARIO in modelo.bruto:
        return "saida_invalida", [], []
    por_id = {t.id: t for t in enviados}
    validas = [por_id[i] for i in dict.fromkeys(modelo.fontes) if i in por_id]
    desconhecidas = [i for i in modelo.fontes if i not in por_id]
    return modelo.situacao, validas, desconhecidas


def responder(pergunta: str, idioma: str = "pt", modo: str = "contexto-completo", cliente=None) -> Resultado:
    if modo not in MODOS:
        raise ValueError(f"modo '{modo}' ainda não existe. Modos: {', '.join(MODOS)}")
    semelhanca = None
    try:
        if modo == "busca-local":
            enviados, semelhanca = trechos_por_busca(pergunta, idioma, cliente)
            limiar = config()["busca"]["limiar_similaridade"]
            if not enviados or semelhanca < limiar:   # nada parecido na base: nem chama o Gemini
                return Resultado(pergunta, idioma, "sem_contexto", mensagem_sem_informacao(idioma),
                                 trechos_enviados=len(enviados), semelhanca_max=semelhanca)
        else:
            enviados = trechos_do_idioma(idioma)
        entrada = montar_entrada(enviados, pergunta)
        modelo = gerar_resposta(INSTRUCOES, entrada, cliente)
    except NotImplementedError:   # função do Ryan ainda não escrita: não é erro do Gemini, mostrar claro
        raise
    except Exception as erro:  # rede, cota (429), servidor (5xx), tempo esgotado...
        codigo = getattr(erro, "status_code", None)
        return Resultado(pergunta, idioma, "erro_llm", "", semelhanca_max=semelhanca,
                         erro=f"{type(erro).__name__}" + (f" (HTTP {codigo})" if codigo else ""))

    situacao, fontes, desconhecidas = conferir(modelo, enviados)
    return Resultado(
        pergunta=pergunta,
        idioma=idioma,
        situacao=situacao,
        resposta=modelo.resposta if situacao != "saida_invalida" else "",
        fontes=fontes,
        fontes_desconhecidas=desconhecidas,
        trechos_enviados=len(enviados),
        tokens_entrada=modelo.tokens_entrada,
        tokens_saida=modelo.tokens_saida,
        ms=modelo.ms,
        semelhanca_max=semelhanca,
    )
