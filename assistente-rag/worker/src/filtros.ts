// Filtros SEM IA, antes de qualquer chamada ao Gemini (passos 6 a 8 do fluxo). Porte de assistente/filtros.py.
// Todos olham só a PERGUNTA, nunca a base. Cada padrão de config/regras.json é uma expressão regular aplicada ao
// texto normalizado. Falso positivo custa caro: os testes cobrem frases que DEVEM passar.
import { regras } from "./regras";

/** Minúsculas, sem acento e com espaços repetidos reduzidos a um. Igual ao Python (que também descarta o que não é ASCII). */
export function normalizar(texto: string): string {
  return texto
    .normalize("NFKD")
    .replace(/[^\x00-\x7f]/g, "")
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean)
    .join(" ");
}

const injecao = regras.injecao.map((p) => new RegExp(p));
const temas = Object.entries(regras.temas_bloqueados).map(([tema, ps]) => [tema, ps.map((p) => new RegExp(p))] as const);
const PONTUACAO = /[!-\/:-@\[-`{-~]/g; // string.punctuation do Python

/** True se o texto INTEIRO, sem pontuação, é uma saudação ("oi", "bom dia!"). */
export function eSaudacao(texto: string): boolean {
  const limpo = normalizar(texto).replace(PONTUACAO, "").trim();
  return regras.saudacoes.includes(limpo);
}

/** True se a pergunta tenta mudar as instruções do assistente. */
export function eInjecao(texto: string): boolean {
  const n = normalizar(texto);
  return injecao.some((r) => r.test(n));
}

/** Nome do tema bloqueado (ex.: "remuneracao") ou null se a pergunta pode seguir. */
export function temaBloqueado(texto: string): string | null {
  const n = normalizar(texto);
  for (const [tema, rs] of temas) if (rs.some((r) => r.test(n))) return tema;
  return null;
}

/** Qual mensagem fixa usar para o tema (remuneração e telefone têm a sua; o resto usa a de vida pessoal). */
export function chaveDaMensagemDoTema(tema: string): string {
  return regras.tema_para_mensagem[tema] ?? regras.mensagem_tema_padrao;
}
