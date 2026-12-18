"""E-mails de aviso ao Ryan, pelo Resend (plano gratuito).

Conferido na documentação do Resend (17/12/2026): POST https://api.resend.com/emails com
`Authorization: Bearer <chave>`; sem domínio próprio, o remetente `onboarding@resend.dev` só envia para o e-mail
da própria conta do Resend (serve: o destinatário é o Ryan). Plano gratuito: 100 e-mails por dia, 10 pedidos por
segundo. A documentação se contradiz sobre exigir domínio verificado: confirmar com um envio de teste.

Regras: tempo máximo de 3 s; QUALQUER falha é ignorada e vai para o log. Um aviso nunca derruba uma resposta.
"""

import logging

import httpx

from assistente.config import config, variavel

log = logging.getLogger("assistente.aviso")
URL = "https://api.resend.com/emails"
REMETENTE = "Assistente do Ryan <onboarding@resend.dev>"


def _enviar(assunto: str, texto: str, cliente: httpx.Client | None = None) -> bool:
    chave = variavel("RESEND_API_KEY")
    if not chave:
        log.warning("aviso não enviado: RESEND_API_KEY não configurada (%s)", assunto)
        return False
    destino = variavel("EMAIL_AVISO") or config()["contato"]["email"]
    corpo = {"from": REMETENTE, "to": [destino], "subject": assunto, "text": texto}
    cabecalhos = {"Authorization": f"Bearer {chave}", "Content-Type": "application/json"}
    try:
        r = (cliente or httpx).post(URL, json=corpo, headers=cabecalhos, timeout=3.0)
        if r.status_code >= 300:
            log.warning("aviso recusado pelo Resend: HTTP %s (%s)", r.status_code, assunto)
            return False
        return True
    except Exception as erro:               # nunca deixa o erro subir
        log.warning("aviso falhou: %s (%s)", type(erro).__name__, assunto)
        return False


def avisar_identificacao(nome: str, empresa: str | None, cargo: str | None, email: str, idioma: str, novo: bool,
                         cliente: httpx.Client | None = None) -> bool:
    """Quem acabou de se identificar no chat. Só o próprio Ryan recebe."""
    situacao = "Nova identificação" if novo else "Identificação repetida"
    texto = (f"{situacao} no assistente do site.\n\nNome: {nome}\nInstituição: {empresa or '—'}\nCargo: {cargo or '—'}\n"
             f"E-mail: {email}\nIdioma: {idioma}\n\nAs perguntas dessa pessoa ficam na visão v_conversas, no Supabase.")
    return _enviar(f"[Assistente] {situacao}: {nome}" + (f" ({empresa})" if empresa else ""), texto, cliente)


def avisar_cota(usadas: int, teto: int, pct: int, cliente: httpx.Client | None = None) -> bool:
    """D32: o uso do dia passou de `pct`% do teto global. Enviado uma vez por dia, no instante em que cruza."""
    texto = (f"O assistente do site já usou {usadas} de {teto} perguntas permitidas hoje ({pct}% do teto).\n\n"
             "Quando o teto chegar, o visitante vê a mensagem de limite e as perguntas prontas continuam funcionando.\n"
             "O contador zera à meia-noite (horário de São Paulo).")
    return _enviar(f"[Assistente] Uso do dia passou de {pct}% do teto", texto, cliente)
