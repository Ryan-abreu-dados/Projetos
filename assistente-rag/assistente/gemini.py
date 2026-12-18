"""Chamada ao Gemini pela Interactions API, com saída estruturada (JSON).

Conferido no SDK google-genai 3.2 e em aistudio.google.com/docs/interactions-overview (12/11/2026):
- client.interactions.create(model=, input=, system_instruction=, store=, generation_config=,
  response_format=, timeout=)  -> o timeout é em segundos.
- O texto da resposta fica em interacao.output_text; os tokens, em interacao.usage
  (total_input_tokens, total_output_tokens).
- Erros HTTP sobem como exceções com o atributo status_code. O próprio SDK repete a chamada
  em 408, 409, 429 e 5xx; aqui limitamos a UMA nova tentativa (attempts=2), só em 429 e 5xx.
"""

import json
import time
from dataclasses import dataclass, field

from google import genai
from google.genai import types

from assistente.config import chave_gemini, config

SITUACOES = ("respondida", "sem_informacao", "fora_do_escopo")

# Formato que o modelo é obrigado a seguir. "situacao" vem primeiro de propósito:
# o modelo decide se sabe ANTES de escrever a resposta.
ESQUEMA_RESPOSTA = {
    "type": "object",
    "properties": {
        "situacao": {"type": "string", "enum": list(SITUACOES)},
        "resposta": {"type": "string"},
        "fontes": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["situacao", "resposta", "fontes"],
}


@dataclass
class RespostaModelo:
    situacao: str                  # uma de SITUACOES, ou "saida_invalida"
    resposta: str
    fontes: list[str] = field(default_factory=list)   # ids como "t3"
    tokens_entrada: int = 0
    tokens_saida: int = 0
    ms: int = 0                    # tempo da chamada, em milissegundos
    bruto: str = ""                # o texto exatamente como veio do modelo
    modelo_usado: str = ""         # qual modelo respondeu (o principal ou o alternativo)


def criar_cliente() -> genai.Client:
    """Cliente do Gemini SEM nova tentativa automática do SDK.

    Medido em 17/12/2026: com attempts=2 o SDK esperava ~30 s antes de repetir uma falha passageira (cerca de 1 em
    5 chamadas), e o visitante ficava 35 s olhando "procurando...". Sem isso, a falha volta em menos de 4 s e o
    PROJETO decide o que fazer: tentar de novo na hora e, se preciso, usar o modelo alternativo.
    """
    return genai.Client(
        api_key=chave_gemini(),
        http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1)),
    )


def vale_tentar_de_novo(erro: Exception) -> bool:
    """Falha passageira (tempo esgotado, rede, 408, 429, 5xx): vale tentar de novo. 400, 401, 403, 404: não adianta."""
    codigo = getattr(erro, "status_code", None)
    return codigo is None or codigo in (408, 429) or codigo >= 500


def interpretar(texto: str) -> tuple[str, str, list[str]]:
    """Confere se o texto é um JSON no formato combinado. Se não for, devolve 'saida_invalida'."""
    try:
        dados = json.loads(texto)
    except (json.JSONDecodeError, TypeError):
        return "saida_invalida", "", []
    if not isinstance(dados, dict):
        return "saida_invalida", "", []
    situacao, resposta, fontes = dados.get("situacao"), dados.get("resposta"), dados.get("fontes")
    if situacao not in SITUACOES or not isinstance(resposta, str) or not isinstance(fontes, list):
        return "saida_invalida", "", []
    return situacao, resposta, [str(f) for f in fontes]


def gerar_resposta(instrucoes: str, entrada: str, cliente: genai.Client | None = None) -> RespostaModelo:
    """Envia as instruções e a entrada ao Gemini e devolve a resposta já interpretada."""
    cfg = config()["modelos"]
    cliente = cliente or criar_cliente()
    modelos = [cfg["resposta"]] + ([cfg["resposta_alternativo"]] if cfg.get("resposta_alternativo") else [])

    inicio = time.perf_counter()
    ultimo_erro: Exception | None = None
    for modelo in modelos:                      # principal; se falhar de um jeito passageiro, o alternativo
        try:
            interacao = cliente.interactions.create(
                model=modelo,
                store=False,                          # o Google não guarda a conversa
                system_instruction=instrucoes,
                input=entrada,
                generation_config={
                    "thinking_level": cfg["raciocinio"],
                    "max_output_tokens": cfg["max_tokens_saida"],
                },
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": ESQUEMA_RESPOSTA,
                },
                timeout=cfg["tempo_max_s"],
            )
            modelo_usado = modelo
            break
        except Exception as erro:
            ultimo_erro = erro
            if not vale_tentar_de_novo(erro):
                raise
    else:
        raise ultimo_erro
    ms = round((time.perf_counter() - inicio) * 1000)

    texto = interacao.output_text or ""
    situacao, resposta, fontes = interpretar(texto)
    uso = interacao.usage
    return RespostaModelo(
        situacao=situacao,
        resposta=resposta,
        fontes=fontes,
        tokens_entrada=(uso.total_input_tokens or 0) if uso else 0,
        tokens_saida=(uso.total_output_tokens or 0) if uso else 0,
        ms=ms,
        bruto=texto,
        modelo_usado=modelo_usado,
    )


# ------------------------------------------------------------------------------------------------
# Embeddings (Parte 4). Conferido em aistudio.google.com/docs/embeddings e no SDK (15/12/2026):
# - client.models.embed_content(model=, contents=, config=EmbedContentConfig(output_dimensionality=))
# - o vetor fica em resposta.embeddings[0].values
# - gemini-embedding-2 não aceita task_type: a tarefa vai num prefixo no próprio texto
# - UM texto por pedido (vários textos viram um vetor só)
# ------------------------------------------------------------------------------------------------
import numpy as np


def formatar_documento(titulo: str, secao: str, texto: str) -> str:
    """O texto do trecho, no formato que o modelo de embedding pede para documentos."""
    return f"title: {titulo} — {secao} | text: {texto}"


def formatar_pergunta(pergunta: str) -> str:
    """A pergunta, no formato que o modelo de embedding pede para consultas de pergunta e resposta."""
    return f"task: question answering | query: {pergunta}"


def _embed(texto: str, cliente: genai.Client | None) -> list[float]:
    cfg = config()["modelos"]
    cliente = cliente or criar_cliente()
    for tentativa in (1, 2):                    # uma nova tentativa imediata em falha passageira
        try:
            resposta = cliente.models.embed_content(
                model=cfg["embedding"],
                contents=texto,
                config=types.EmbedContentConfig(
                    output_dimensionality=cfg["dimensoes"],
                    http_options=types.HttpOptions(timeout=int(cfg["tempo_embedding_s"] * 1000)),
                ),
            )
            break
        except Exception as erro:
            if tentativa == 2 or not vale_tentar_de_novo(erro):
                raise
            time.sleep(0.3)
    vetor = np.array(resposta.embeddings[0].values, dtype=float)
    return (vetor / np.linalg.norm(vetor)).tolist()   # tamanho 1: garante que a conta de semelhança é limpa


def embed_documento(titulo: str, secao: str, texto: str, cliente: genai.Client | None = None) -> list[float]:
    return _embed(formatar_documento(titulo, secao, texto), cliente)


def embed_pergunta(pergunta: str, cliente: genai.Client | None = None) -> list[float]:
    return _embed(formatar_pergunta(pergunta), cliente)
