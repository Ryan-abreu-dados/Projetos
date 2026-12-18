"""Conferência da saída do modelo (as sete conferências de docs/assistente-rag/06-regras-e-prompt.md).

O código, e não o modelo, decide o que o visitante vê. Na dúvida, fechar: qualquer conferência que reprova
troca a resposta por uma mensagem fixa com o contato do Ryan.

Ordem aqui: 1 JSON, 2 canário, 3 recusa do modelo, 4 fontes, 5 links, 7 números e nomes, 6 tamanho
(o corte só vem depois de conferir o texto inteiro).
"""

import re
from dataclasses import dataclass, field

from assistente.config import config
from assistente.filtros import normalizar
from assistente.gemini import interpretar
from assistente.prompt import CANARIO, TrechoNumerado
from assistente.regras import mensagem, regras


@dataclass
class SaidaConferida:
    situacao: str                       # respondida, sem_informacao, fora_do_escopo ou saida_invalida
    resposta: str                       # o texto que o visitante vê
    fontes: list[TrechoNumerado] = field(default_factory=list)   # só em "respondida"
    motivo: str = ""                    # por que reprovou, para o registro (nunca vai ao visitante)


_LINK = re.compile(r"(?:https?://|www\.)[^\s<>\"')\]]+|[\w.+-]+@[\w-]+(?:\.[\w-]+)+|\b[\w-]+(?:\.[\w-]+)*\.(?:com|org|net|io|dev|br|co|app)\b(?:/[^\s<>\"')\]]*)?", re.I)
_NUMERO = re.compile(r"\d+(?:[.,]\d+)*")
_NOME = re.compile(r"[A-ZÀ-Ý][\wÀ-ÿ'-]*")


def _permitidos() -> list[str]:
    c = config()["contato"]
    return [normalizar(x) for x in (regras()["links_permitidos"] + [c["email"], c["linkedin"], c["github"]])]


def _links_nao_permitidos(resposta: str) -> list[str]:
    """Conferência 5: todo link ou e-mail da resposta precisa estar na lista de permitidos."""
    permitidos = _permitidos()
    ruins = []
    for achado in _LINK.findall(resposta):
        limpo = normalizar(achado.rstrip(".,;:!?"))
        limpo = re.sub(r"^https?://(www\.)?", "", limpo)
        if not any(limpo.startswith(re.sub(r"^https?://(www\.)?", "", p)) or p.endswith(limpo) or limpo in p for p in permitidos):
            ruins.append(achado)
    return ruins


def _origem(enviados: list[TrechoNumerado], pergunta: str) -> str:
    """Todo o texto que a resposta pode citar: trechos enviados, a pergunta e o contato público do Ryan."""
    c = config()["contato"]
    partes = [t.trecho.texto + " " + t.trecho.secao + " " + t.rotulo for t in enviados]
    partes += [pergunta, c["email"], c["linkedin"], c["github"]]
    return normalizar(" ".join(partes))


def _numeros_e_nomes_sem_origem(resposta: str, origem: str) -> list[str]:
    """Conferência 7 (D33): número ou nome próprio que não está nos trechos enviados (nem na pergunta).

    Nome próprio = palavra de inicial maiúscula que NÃO abre uma frase.
    """
    faltando = []
    for n in _NUMERO.findall(resposta):
        n = n.rstrip(".,")
        if n not in origem:
            faltando.append(n)
    for m in _NOME.finditer(resposta):
        palavra = m.group(0).strip("'-")
        antes = resposta[:m.start()].rstrip()
        if len(palavra) < 3 or not antes or antes[-1] in ".!?:\n":
            continue                                   # abre frase: maiúscula normal, não é nome
        if normalizar(palavra) not in origem:
            faltando.append(palavra)
    return list(dict.fromkeys(faltando))


def _cortar(resposta: str, maximo: int) -> str:
    """Conferência 6: até `maximo` caracteres, cortando no fim da última frase que cabe."""
    if len(resposta) <= maximo:
        return resposta
    recorte = resposta[:maximo]
    fim = max(recorte.rfind(". "), recorte.rfind("! "), recorte.rfind("? "))
    if recorte.endswith((".", "!", "?")):
        fim = len(recorte) - 1
    return recorte[:fim + 1].strip() if fim > 0 else recorte.rstrip() + "…"


def conferir_saida(bruto: str, enviados: list[TrechoNumerado], pergunta: str, idioma: str) -> SaidaConferida:
    # 1) JSON no formato combinado
    situacao, resposta, ids = interpretar(bruto)
    if situacao == "saida_invalida":
        return SaidaConferida("saida_invalida", mensagem("erro", idioma), motivo="json_invalido")
    # 2) código-canário: as instruções vazaram
    if CANARIO in bruto:
        return SaidaConferida("saida_invalida", mensagem("erro", idioma), motivo="canario")
    # 3) o modelo recusou: o texto dele é descartado, vale a mensagem fixa
    if situacao in ("sem_informacao", "fora_do_escopo"):
        return SaidaConferida(situacao, mensagem(situacao, idioma))
    # 4) respondida precisa citar ao menos uma fonte, e todas precisam ter sido enviadas
    por_id = {t.id: t for t in enviados}
    if not ids or any(i not in por_id for i in ids):
        return SaidaConferida("sem_informacao", mensagem("sem_informacao", idioma), motivo="fonte_invalida")
    # 5) links e e-mails só os permitidos
    ruins = _links_nao_permitidos(resposta)
    if ruins:
        return SaidaConferida("saida_invalida", mensagem("erro", idioma), motivo="link_nao_permitido: " + ", ".join(ruins))
    # 7) números e nomes próprios precisam estar nos trechos
    faltando = _numeros_e_nomes_sem_origem(resposta, _origem(enviados, pergunta))
    if faltando:
        return SaidaConferida("sem_informacao", mensagem("sem_informacao", idioma), motivo="sem_origem: " + ", ".join(faltando))
    # 6) tamanho
    resposta = _cortar(resposta, config()["limites"]["resposta_max"])
    fontes = [por_id[i] for i in dict.fromkeys(ids)]
    return SaidaConferida("respondida", resposta, fontes)
