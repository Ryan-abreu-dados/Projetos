// O fluxo completo de uma pergunta escrita (passos 5 a 14 de docs/assistente-rag/02-arquitetura.md). Porte de fluxo.py.
// - NENHUMA exceção escapa: todo erro vira uma situação (erro_llm, erro_interno...).
// - Na dúvida, FECHAR: qualquer falha dá uma mensagem fixa com o contato do Ryan.
// - Perguntas barradas pelos filtros e as sem contexto (abaixo do limiar) NÃO chamam o Gemini.
// - As dependências (embedding, busca, geração) são passadas como parâmetro: os testes não usam a rede.
import { buscarTrechosVetor, type LinhaBusca } from "./banco";
import { CONFIG, type Env } from "./config";
import { chaveDaMensagemDoTema, eInjecao, eSaudacao, temaBloqueado } from "./filtros";
import { embedPergunta, gerarResposta, type RespostaModelo } from "./gemini";
import { detectarIdioma } from "./idioma";
import { INSTRUCOES, montarEntrada, numerar, type Trecho, type TrechoNumerado } from "./prompt";
import { mensagem } from "./regras";
import { conferirSaida } from "./saida";

export interface Resultado {
  pergunta: string;
  idioma: string;
  situacao: string;
  resposta: string;
  fontes: TrechoNumerado[];
  fontesExibidas: { rotulo: string; url: string | null }[];
  trechos: { id: number; documento_id: string; similaridade: number; posicao: number }[];
  semelhancaMax: number | null;
  trechosEnviados: number;
  tokensEntrada: number;
  tokensSaida: number;
  ms: number;
  msEmbedding: number;
  msBusca: number;
  msLlm: number;
  modelo: string;
  versaoRegras: string;
  motivo: string;
  erro: string;
}

export interface Deps {
  embed: (pergunta: string) => Promise<number[]>;
  buscar: (vetor: number[], idioma: string, k: number) => Promise<LinhaBusca[]>;
  gerar: (instrucoes: string, entrada: string) => Promise<RespostaModelo>;
}

export const depsPadrao = (env: Env, f: typeof fetch = fetch): Deps => ({
  embed: (p) => embedPergunta(env, p, f),
  buscar: (v, idioma, k) => buscarTrechosVetor(env, v, idioma, k, f),
  gerar: (instrucoes, entrada) => gerarResposta(env, instrucoes, entrada, f),
});

/** Rótulo e link montados pelo CÓDIGO a partir dos trechos citados. O modelo nunca escreve a fonte. */
function fontesExibidas(citadas: TrechoNumerado[], linhas: LinhaBusca[]) {
  const urls = new Map(linhas.map((l) => [l.documento_id, l.url ?? null]));
  const vistas = new Set<string>();
  const saida: { rotulo: string; url: string | null }[] = [];
  for (const t of citadas) {
    const rotulo = t.rotulo.split(" — ")[0];
    const url = urls.get(t.trecho.documentoId) ?? null;
    const chave = `${rotulo}\u0000${url}`;
    if (!vistas.has(chave)) {
      vistas.add(chave);
      saida.push({ rotulo, url });
    }
  }
  return saida;
}

const novo = (pergunta: string, idioma: string): Resultado => ({
  pergunta, idioma, situacao: "erro_interno", resposta: "", fontes: [], fontesExibidas: [], trechos: [], semelhancaMax: null,
  trechosEnviados: 0, tokensEntrada: 0, tokensSaida: 0, ms: 0, msEmbedding: 0, msBusca: 0, msLlm: 0,
  modelo: CONFIG.modelos.resposta, versaoRegras: CONFIG.versaoRegras, motivo: "", erro: "",
});

/** Resposta em português sem nenhum acento, mas com palavras que levam acento: o modelo escreveu "nao", "formacao"... */
export function semAcentos(texto: string): boolean {
  if (texto.length < 40 || /[áàâãéêíóôõúç]/i.test(texto)) return false;
  return /\b(nao|sao|tambem|voce|formacao|experiencia|areas?|programacao|solucao|ciencia|e um|e uma)\b/i.test(texto);
}

export async function responder(pergunta: string, idiomaPagina: string, deps: Deps): Promise<Resultado> {
  const inicio = Date.now();
  const r = novo(pergunta, idiomaPagina);
  try {
    return await fluxo(r, pergunta, idiomaPagina, deps, inicio);
  } catch (e) { // nenhuma exceção escapa
    r.situacao = "erro_interno";
    r.resposta = mensagem("erro", r.idioma);
    r.erro = (e as Error)?.name ?? "Erro";
    r.ms = Date.now() - inicio;
    return r;
  }
}

function fechar(r: Resultado, situacao: string, texto: string, inicio: number, extra: Partial<Resultado> = {}): Resultado {
  Object.assign(r, { situacao, resposta: texto, ms: Date.now() - inicio }, extra);
  return r;
}

async function fluxo(r: Resultado, pergunta: string, idiomaPagina: string, deps: Deps, inicio: number): Promise<Resultado> {
  // 5) idioma da pergunta (empate: o da página)
  const idioma = (r.idioma = detectarIdioma(pergunta, idiomaPagina));
  // 6) saudação pura
  if (eSaudacao(pergunta)) return fechar(r, "saudacao", mensagem("saudacao", idioma), inicio);
  // 7) tentativa de mudar as instruções (mesma resposta de fora do escopo: não dizer que detectou)
  if (eInjecao(pergunta)) return fechar(r, "bloqueada_injecao", mensagem("fora_do_escopo", idioma), inicio);
  // 8) tema bloqueado
  const tema = temaBloqueado(pergunta);
  if (tema) return fechar(r, "bloqueada_tema", mensagem(chaveDaMensagemDoTema(tema), idioma), inicio, { motivo: tema });

  // 9) embedding da pergunta
  let t0 = Date.now();
  let vetor: number[];
  try {
    vetor = await deps.embed(pergunta);
  } catch (e) {
    r.msEmbedding = Date.now() - t0;
    return fechar(r, "erro_llm", mensagem("indisponivel", idioma), inicio, { erro: `embedding: ${(e as Error).name}` });
  }
  r.msEmbedding = Date.now() - t0;

  // 10) busca por vetor, 5 trechos (D21)
  t0 = Date.now();
  let linhas: LinhaBusca[];
  try {
    linhas = await deps.buscar(vetor, idioma, CONFIG.busca.trechos);
  } catch (e) {
    r.msBusca = Date.now() - t0;
    return fechar(r, "erro_interno", mensagem("indisponivel", idioma), inicio, { erro: `busca: ${(e as Error).name}` });
  }
  r.msBusca = Date.now() - t0;
  r.trechos = linhas.map((l, n) => ({ id: l.id, documento_id: l.documento_id, similaridade: Math.round(Number(l.similaridade) * 1e4) / 1e4, posicao: n + 1 }));
  r.semelhancaMax = r.trechos[0]?.similaridade ?? null;
  r.trechosEnviados = linhas.length;

  // 11) nada parecido na base: nem chama o Gemini
  if (linhas.length === 0 || (r.semelhancaMax as number) < CONFIG.busca.limiarSimilaridade) {
    return fechar(r, "sem_contexto", mensagem("sem_informacao", idioma), inicio);
  }

  // 12) geração com saída estruturada. O modelo às vezes escreve o JSON com acentos em código e erra o código
  // ("Ciãncia"). Se a conferência reprovar por isso (JSON quebrado ou nome sem origem), tenta UMA segunda vez.
  const trechos: Trecho[] = linhas.map((l, n) => ({ documentoId: l.documento_id, ordem: n + 1, secao: l.secao, texto: l.texto, tituloDocumento: l.rotulo_fonte }));
  const rotulos = Object.fromEntries(linhas.map((l) => [l.documento_id, l.rotulo_fonte]));
  const enviados = numerar(trechos, rotulos);
  const entrada = montarEntrada(enviados, pergunta);
  let entradaAtual = entrada;
  let conferida = conferirSaida("", enviados, pergunta, idioma);
  for (const tentativa of [1, 2]) {
    t0 = Date.now();
    let modelo: RespostaModelo;
    try {
      modelo = await deps.gerar(INSTRUCOES, entradaAtual);
    } catch (e) {
      r.msLlm += Date.now() - t0;
      const status = (e as { status?: number | null }).status;
      return fechar(r, "erro_llm", mensagem("indisponivel", idioma), inicio, { erro: `geracao: ${(e as Error).name}` + (status ? ` (HTTP ${status})` : "") });
    }
    r.msLlm += Date.now() - t0;
    r.tokensEntrada += modelo.tokensEntrada;
    r.tokensSaida += modelo.tokensSaida;
    r.modelo = modelo.modeloUsado || r.modelo;
    // 13) conferência da saída
    conferida = conferirSaida(modelo.bruto, enviados, pergunta, idioma);
    if (tentativa === 1 && ["json_invalido", "sem_origem"].includes(conferida.motivo.split(":")[0])) continue;
    // O modelo às vezes responde em português sem acentos ("nao", "formacao"). Pede de novo, com o aviso explícito.
    if (tentativa === 1 && conferida.situacao === "respondida" && idioma === "pt" && semAcentos(conferida.resposta)) {
      entradaAtual = `${entrada}\n\nIMPORTANTE: escreva a resposta com a acentuação correta do português (é, ã, ç, ô...).`;
      continue;
    }
    break;
  }
  r.fontes = conferida.fontes;
  r.fontesExibidas = conferida.situacao === "respondida" ? fontesExibidas(conferida.fontes, linhas) : [];
  // 14) tudo certo: resposta do modelo + fontes
  return fechar(r, conferida.situacao, conferida.resposta, inicio, { motivo: conferida.motivo });
}
