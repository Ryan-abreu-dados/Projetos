// E-mails de aviso ao Ryan. Caminho 1 (preferido): Cloudflare Email Sending pelo binding EMAIL, grátis para endereços
// verificados na conta (o do Ryan). Caminho 2 (reserva): Resend. Porte de aviso.py.
// POST https://api.resend.com/emails com `Authorization: Bearer <chave>`. Sem domínio próprio, o remetente
// `onboarding@resend.dev` só envia para o e-mail da própria conta do Resend (serve: o destinatário é o Ryan).
// Regras: tempo máximo de 3 s; QUALQUER falha é ignorada e vai para o log. Um aviso nunca derruba uma resposta.
import { CONFIG, type Env } from "./config";

const URL_RESEND = "https://api.resend.com/emails";
const REMETENTE = "Assistente do Ryan <onboarding@resend.dev>";
const REMETENTE_CLOUDFLARE = "Assistente do Ryan <assistente@ryanabreu.com.br>";

export async function enviar(env: Env, assunto: string, texto: string, f: typeof fetch = fetch): Promise<boolean> {
  if (env.EMAIL) {
    try {
      await env.EMAIL.send({ from: REMETENTE_CLOUDFLARE, to: env.EMAIL_AVISO || CONFIG.contato.email, subject: assunto, text: texto });
      return true;
    } catch (e) {
      console.warn(`aviso falhou na Cloudflare: ${(e as Error).name} (${assunto})`);
      // cai para o Resend, se houver chave
    }
  }
  if (!env.RESEND_API_KEY) {
    console.warn(`aviso não enviado: RESEND_API_KEY não configurada (${assunto})`);
    return false;
  }
  const destino = env.EMAIL_AVISO || CONFIG.contato.email;
  try {
    const r = await f(URL_RESEND, {
      method: "POST",
      headers: { Authorization: `Bearer ${env.RESEND_API_KEY}`, "Content-Type": "application/json" },
      body: JSON.stringify({ from: REMETENTE, to: [destino], subject: assunto, text: texto }),
      signal: AbortSignal.timeout(3000),
    });
    if (r.status >= 300) {
      console.warn(`aviso recusado pelo Resend: HTTP ${r.status} (${assunto})`);
      return false;
    }
    return true;
  } catch (e) {
    console.warn(`aviso falhou: ${(e as Error).name} (${assunto})`);
    return false;
  }
}

/** Quem acabou de se identificar no chat. Só o próprio Ryan recebe. */
export function avisarIdentificacao(env: Env, c: { nome: string; empresa: string | null; cargo: string | null; email: string; idioma: string }, novo: boolean, f?: typeof fetch) {
  const situacao = novo ? "Nova identificação" : "Identificação repetida";
  const texto = `${situacao} no assistente do site.\n\nNome: ${c.nome}\nInstituição: ${c.empresa ?? "—"}\nCargo: ${c.cargo ?? "—"}\nE-mail: ${c.email}\nIdioma: ${c.idioma}\n\nAs perguntas dessa pessoa ficam na visão v_conversas, no Supabase.`;
  return enviar(env, `[Assistente] ${situacao}: ${c.nome}${c.empresa ? ` (${c.empresa})` : ""}`, texto, f);
}

/** D32: o uso do dia passou de `pct`% do teto global. Enviado uma vez por dia, no instante em que cruza. */
export function avisarCota(env: Env, usadas: number, teto: number, pct: number, f?: typeof fetch) {
  const texto = `O assistente do site já usou ${usadas} de ${teto} perguntas permitidas hoje (${pct}% do teto).\n\nQuando o teto chegar, o visitante vê a mensagem de limite e as perguntas prontas continuam funcionando.\nO contador zera à meia-noite (horário de São Paulo).`;
  return enviar(env, `[Assistente] Uso do dia passou de ${pct}% do teto`, texto, f);
}
