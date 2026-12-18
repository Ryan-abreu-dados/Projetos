// Conferência da saída do modelo (as sete conferências de docs/assistente-rag/06-regras-e-prompt.md). Porte de saida.py.
// O código, e não o modelo, decide o que o visitante vê. Na dúvida, fechar: qualquer conferência que reprova troca a
// resposta por uma mensagem fixa com o contato do Ryan.
// Ordem: 1 JSON, 2 canário, 3 recusa do modelo, 4 fontes, 5 links, 7 números e nomes, 6 tamanho.
import { CONFIG } from "./config";
import { normalizar } from "./filtros";
import { CANARIO, type TrechoNumerado } from "./prompt";
import { mensagem, regras } from "./regras";

export const SITUACOES = ["respondida", "sem_informacao", "fora_do_escopo"] as const;

export interface SaidaConferida {
  situacao: string; // respondida, sem_informacao, fora_do_escopo ou saida_invalida
  resposta: string; // o texto que o visitante vê
  fontes: TrechoNumerado[]; // só em "respondida"
  motivo: string; // por que reprovou, para o registro (nunca vai ao visitante)
}

/** Confere se o texto é um JSON no formato combinado. Se não for, devolve situacao "saida_invalida". */
export function interpretar(texto: string): { situacao: string; resposta: string; fontes: string[] } {
  const ruim = { situacao: "saida_invalida", resposta: "", fontes: [] as string[] };
  let dados: unknown;
  try {
    dados = JSON.parse(texto);
  } catch {
    return ruim;
  }
  if (typeof dados !== "object" || dados === null || Array.isArray(dados)) return ruim;
  const d = dados as Record<string, unknown>;
  if (!SITUACOES.includes(d.situacao as never) || typeof d.resposta !== "string" || !Array.isArray(d.fontes)) return ruim;
  return { situacao: d.situacao as string, resposta: d.resposta, fontes: d.fontes.map((f) => String(f)) };
}

const LINK = /(?:https?:\/\/|www\.)[^\s<>"')\]]+|[\w.+-]+@[\w-]+(?:\.[\w-]+)+|\b[\w-]+(?:\.[\w-]+)*\.(?:com|org|net|io|dev|br|co|app)\b(?:\/[^\s<>"')\]]*)?/gi;
const NUMERO = /\d+(?:[.,]\d+)*/g;
const NOME = /[A-ZÀ-Ý][\wÀ-ÿ'-]*/gu;
const SEM_PREFIXO = (s: string) => s.replace(/^https?:\/\/(www\.)?/, "");

function permitidos(): string[] {
  const c = CONFIG.contato;
  return [...regras.links_permitidos, c.email, c.linkedin, c.github].map(normalizar);
}

/** Conferência 5: todo link ou e-mail da resposta precisa estar na lista de permitidos. */
export function linksNaoPermitidos(resposta: string): string[] {
  const ok = permitidos();
  const ruins: string[] = [];
  for (const achado of resposta.match(LINK) ?? []) {
    const limpo = SEM_PREFIXO(normalizar(achado.replace(/[.,;:!?]+$/, "")));
    if (!ok.some((p) => limpo.startsWith(SEM_PREFIXO(p)) || p.endsWith(limpo) || p.includes(limpo))) ruins.push(achado);
  }
  return ruins;
}

/** Todo o texto que a resposta pode citar: trechos enviados, a pergunta e o contato público do Ryan. */
function origem(enviados: TrechoNumerado[], pergunta: string): string {
  const c = CONFIG.contato;
  const partes = enviados.map((t) => `${t.trecho.texto} ${t.trecho.secao} ${t.rotulo}`);
  partes.push(pergunta, c.email, c.linkedin, c.github);
  return normalizar(partes.join(" "));
}

/**
 * Conferência 7 (D33): número ou nome próprio que não está nos trechos enviados (nem na pergunta).
 * Nome próprio = palavra de inicial maiúscula que NÃO abre uma frase.
 */
export function numerosENomesSemOrigem(resposta: string, orig: string): string[] {
  const faltando: string[] = [];
  for (const m of resposta.match(NUMERO) ?? []) {
    const n = m.replace(/[.,]+$/, "");
    if (!orig.includes(n)) faltando.push(n);
  }
  for (const m of resposta.matchAll(NOME)) {
    const palavra = m[0].replace(/^['-]+|['-]+$/g, "");
    const antes = resposta.slice(0, m.index).trimEnd();
    if (palavra.length < 3 || !antes || ".!?:\n".includes(antes[antes.length - 1])) continue; // abre frase: maiúscula normal
    if (!orig.includes(normalizar(palavra))) faltando.push(palavra);
  }
  return [...new Set(faltando)];
}

/** Conferência 6: até `maximo` caracteres, cortando no fim da última frase que cabe. */
export function cortar(resposta: string, maximo: number): string {
  if (resposta.length <= maximo) return resposta;
  const recorte = resposta.slice(0, maximo);
  let fim = Math.max(recorte.lastIndexOf(". "), recorte.lastIndexOf("! "), recorte.lastIndexOf("? "));
  if (/[.!?]$/.test(recorte)) fim = recorte.length - 1;
  return fim > 0 ? recorte.slice(0, fim + 1).trim() : recorte.trimEnd() + "…";
}

export function conferirSaida(bruto: string, enviados: TrechoNumerado[], pergunta: string, idioma: string): SaidaConferida {
  // 1) JSON no formato combinado
  const { situacao, resposta, fontes: ids } = interpretar(bruto);
  if (situacao === "saida_invalida") return { situacao, resposta: mensagem("erro", idioma), fontes: [], motivo: "json_invalido" };
  // 2) código-canário: as instruções vazaram
  if (bruto.includes(CANARIO)) return { situacao: "saida_invalida", resposta: mensagem("erro", idioma), fontes: [], motivo: "canario" };
  // 3) o modelo recusou: o texto dele é descartado, vale a mensagem fixa
  if (situacao === "sem_informacao" || situacao === "fora_do_escopo") return { situacao, resposta: mensagem(situacao, idioma), fontes: [], motivo: "" };
  // 4) respondida precisa citar ao menos uma fonte, e todas precisam ter sido enviadas
  const porId = new Map(enviados.map((t) => [t.id, t]));
  if (ids.length === 0 || ids.some((i) => !porId.has(i))) {
    return { situacao: "sem_informacao", resposta: mensagem("sem_informacao", idioma), fontes: [], motivo: "fonte_invalida" };
  }
  // 5) links e e-mails só os permitidos
  const ruins = linksNaoPermitidos(resposta);
  if (ruins.length) return { situacao: "saida_invalida", resposta: mensagem("erro", idioma), fontes: [], motivo: "link_nao_permitido: " + ruins.join(", ") };
  // 7) números e nomes próprios precisam estar nos trechos
  const faltando = numerosENomesSemOrigem(resposta, origem(enviados, pergunta));
  if (faltando.length) return { situacao: "sem_informacao", resposta: mensagem("sem_informacao", idioma), fontes: [], motivo: "sem_origem: " + faltando.join(", ") };
  // 6) tamanho
  return {
    situacao: "respondida",
    resposta: cortar(resposta, CONFIG.limites.respostaMax),
    fontes: [...new Set(ids)].map((i) => porId.get(i)!),
    motivo: "",
  };
}
