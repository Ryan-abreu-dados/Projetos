// Gemini por HTTP puro (o SDK do Python não roda aqui). Conferido em 18/12/2026 com chamadas reais:
//   POST /v1beta/interactions        corpo {model, input, system_instruction, store, generation_config, response_format}
//                                    resposta: steps[] (tipo "model_output" → content[] tipo "text") e usage.total_*_tokens
//   POST /v1beta/models/<m>:embedContent   corpo {content:{parts:[{text}]}, outputDimensionality}  → embedding.values
// Chave no cabeçalho x-goog-api-key. Sem espera automática: o projeto decide o que fazer em falha passageira
// (tentar de novo na hora e, na geração, usar o modelo alternativo). Medido: a espera automática do SDK segurava ~30 s.
import { CONFIG, type Env } from "./config";

const BASE = "https://generativelanguage.googleapis.com/v1beta";

export const ESQUEMA_RESPOSTA = {
  type: "object",
  properties: {
    situacao: { type: "string", enum: ["respondida", "sem_informacao", "fora_do_escopo"] },
    resposta: { type: "string" },
    fontes: { type: "array", items: { type: "string" } },
  },
  required: ["situacao", "resposta", "fontes"],
};

export class ErroGemini extends Error {
  constructor(public status: number | null, mensagem: string) {
    super(mensagem);
  }
}

/** Falha passageira (tempo esgotado, rede, 408, 429, 5xx): vale tentar de novo. 400, 401, 403, 404: não adianta. */
export function valeTentarDeNovo(erro: unknown): boolean {
  const codigo = erro instanceof ErroGemini ? erro.status : null;
  return codigo === null || codigo === 408 || codigo === 429 || codigo >= 500;
}

export interface RespostaModelo {
  bruto: string; // o texto exatamente como veio do modelo
  tokensEntrada: number;
  tokensSaida: number;
  ms: number;
  modeloUsado: string;
}

export type Buscador = typeof fetch;

async function postar(env: Env, caminho: string, corpo: unknown, tempoS: number, f: Buscador): Promise<any> {
  let r: Response;
  try {
    r = await f(BASE + caminho, {
      method: "POST",
      headers: { "x-goog-api-key": env.GEMINI_API_KEY, "Content-Type": "application/json" },
      body: JSON.stringify(corpo),
      signal: AbortSignal.timeout(tempoS * 1000),
    });
  } catch (e) {
    throw new ErroGemini(null, `rede: ${(e as Error).name}`); // tempo esgotado ou falha de conexão
  }
  if (!r.ok) throw new ErroGemini(r.status, `HTTP ${r.status}`);
  try {
    return await r.json();
  } catch {
    throw new ErroGemini(null, "resposta sem JSON");
  }
}

/** Plano B gratuito: Workers AI (Cloudflare), sem chave. Só a GERAÇÃO usa; a busca (embedding) continua no Gemini.
 *  Medido em 21/12/2026: com response_format o Gemma enche a saída de espaços e corta o JSON; sem ele, com o formato
 *  pedido nas instruções, devolve JSON válido (~2 neurons por pergunta; cota grátis: 10.000 neurons por dia). */
const INSTRUCAO_JSON =
  "\n\nFORMATO DA SAÍDA: responda SOMENTE um objeto JSON em uma linha, sem markdown, com as chaves " +
  'situacao ("respondida", "sem_informacao" ou "fora_do_escopo"), resposta (texto) e fontes (lista de textos).';

async function gerarComWorkersAI(env: Env, instrucoes: string, entrada: string, inicio: number): Promise<RespostaModelo> {
  const m = CONFIG.modelos;
  if (!env.AI) throw new ErroGemini(null, "Workers AI não configurado");
  let r: any;
  try {
    r = await Promise.race([
      env.AI.run(m.respostaReserva, {
        messages: [{ role: "system", content: instrucoes + INSTRUCAO_JSON }, { role: "user", content: entrada }],
        max_tokens: m.maxTokensSaida,
        temperature: 0,
        chat_template_kwargs: { enable_thinking: false },
      }),
      new Promise((_, rej) => setTimeout(() => rej(new Error("tempo")), m.tempoMaxS * 1000)),
    ]);
  } catch (e) {
    throw new ErroGemini(null, `workers-ai: ${(e as Error).message}`);
  }
  const texto: string = r?.choices?.[0]?.message?.content ?? r?.response ?? "";
  return {
    bruto: String(texto).trim(),
    tokensEntrada: r?.usage?.prompt_tokens ?? 0,
    tokensSaida: r?.usage?.completion_tokens ?? 0,
    ms: Date.now() - inicio,
    modeloUsado: m.respostaReserva,
  };
}

/** Envia as instruções e a entrada ao Gemini: modelo principal e, se falhar de um jeito passageiro, o alternativo. */
export async function gerarResposta(env: Env, instrucoes: string, entrada: string, f: Buscador = fetch): Promise<RespostaModelo> {
  const m = CONFIG.modelos;
  const inicio = Date.now();
  let ultimo: unknown;
  for (const modelo of [m.resposta, m.respostaAlternativo]) {
    try {
      const j = await postar(env, "/interactions", {
        model: modelo,
        store: false, // o Google não guarda a conversa
        system_instruction: instrucoes,
        input: entrada,
        generation_config: { thinking_level: m.raciocinio, max_output_tokens: m.maxTokensSaida },
        response_format: { type: "text", mime_type: "application/json", schema: ESQUEMA_RESPOSTA },
      }, m.tempoMaxS, f);
      const texto = (j.steps ?? [])
        .filter((s: any) => s?.type === "model_output")
        .flatMap((s: any) => s.content ?? [])
        .filter((c: any) => c?.type === "text")
        .map((c: any) => c.text ?? "")
        .join("");
      return {
        bruto: texto,
        tokensEntrada: j.usage?.total_input_tokens ?? 0,
        tokensSaida: j.usage?.total_output_tokens ?? 0,
        ms: Date.now() - inicio,
        modeloUsado: modelo,
      };
    } catch (e) {
      ultimo = e;
      if (!valeTentarDeNovo(e)) throw e;
    }
  }
  // Falha passageira nos dois modelos do Gemini (ex.: cota esgotada, 429): tenta o plano B gratuito.
  try {
    return await gerarComWorkersAI(env, instrucoes, entrada, inicio);
  } catch {
    throw ultimo;
  }
}

export const formatarPergunta = (pergunta: string) => `task: question answering | query: ${pergunta}`;

/** Embedding da pergunta (768 números, tamanho 1). Uma nova tentativa imediata em falha passageira. */
export async function embedPergunta(env: Env, pergunta: string, f: Buscador = fetch): Promise<number[]> {
  const m = CONFIG.modelos;
  let j: any;
  for (const tentativa of [1, 2]) {
    try {
      j = await postar(env, `/models/${m.embedding}:embedContent`, {
        content: { parts: [{ text: formatarPergunta(pergunta) }] },
        outputDimensionality: m.dimensoes,
      }, m.tempoEmbeddingS, f);
      break;
    } catch (e) {
      if (tentativa === 2 || !valeTentarDeNovo(e)) throw e;
      await new Promise((r) => setTimeout(r, 300));
    }
  }
  const v: number[] = j?.embedding?.values;
  if (!Array.isArray(v) || v.length === 0) throw new ErroGemini(null, "embedding vazio");
  const norma = Math.sqrt(v.reduce((s, x) => s + x * x, 0));
  return v.map((x) => x / norma);
}
