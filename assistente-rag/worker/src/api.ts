// API do assistente (Cloudflare Worker). Contrato: docs/assistente-rag/03-contratos-api.md. Porte de api.py.
//   GET  /api/saude         a API está de pé (não toca no banco nem no Gemini)
//   POST /api/identificar   cria o contato e abre uma sessão (devolve o token)
//   POST /api/chat          responde uma pergunta escrita
//   GET  /api/manutencao    tarefa diária (Cron Trigger e chamada manual); exige o CRON_SECRET
// Regras: erros SEMPRE no formato {"erro", "mensagem"}; nada de detalhe interno; corpo de até 4 KB; nenhum IP e nenhum
// token guardados (só resumos); estado nenhum na memória: os contadores moram no banco.
import { avisarCota, avisarIdentificacao } from "./aviso";
import { chamarBanco, ErroBanco } from "./banco";
import { CONFIG, type Env } from "./config";
import { depsPadrao, responder, type Deps } from "./fluxo";
import { gerarToken, iguaisEmTempoConstante, ipDoPedido, resumoDoIp, resumoDoToken, tokenBemFormado } from "./identidade";
import { mensagem } from "./regras";

export const VERSAO_API = "1.0.0";
const LIMITE_CORPO = 4096;
const CONTROLE = /[\x00-\x1f\x7f<>]/; // quebra de linha, caractere de controle e < > (HTML) são recusados em nome, e-mail etc.
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const ROTAS: Record<string, string> = { "/api/saude": "GET", "/api/identificar": "POST", "/api/assinar": "POST", "/api/chat": "POST", "/api/manutencao": "GET" };

export interface Contexto {
  waitUntil(p: Promise<unknown>): void;
}
export interface Dependencias {
  fetch: typeof fetch;
  deps?: Deps; // para os testes trocarem embedding, busca e geração
}

class ErroApi extends Error {
  constructor(public status: number, public codigo: string, public chave: string = codigo, public idioma = "pt", public extra: Record<string, unknown> = {}) {
    super(codigo);
  }
}

// Cabeçalhos de segurança em toda resposta da API: não adivinhar o tipo, não guardar em cache (tem token e dado
// pessoal), não ser embutida em outro site e nada de script (a API só devolve JSON).
const SEGURANCA = {
  "X-Content-Type-Options": "nosniff",
  "Cache-Control": "no-store",
  "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
  "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
  "Referrer-Policy": "no-referrer",
};
const json = (corpo: unknown, status = 200, cab: HeadersInit = {}) =>
  new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json; charset=utf-8", ...SEGURANCA, ...cab } });
const erroResposta = (status: number, codigo: string, chave: string, idioma = "pt", extra: Record<string, unknown> = {}) =>
  json({ erro: codigo, mensagem: mensagem(chave, idioma), ...extra }, status);

// ---------------------------------------------------------------------------------------------------------------
// CORS
// ---------------------------------------------------------------------------------------------------------------
const origens = (env: Env) => (env.ORIGENS_PERMITIDAS || "http://localhost:4321").split(",").map((o) => o.trim()).filter(Boolean);

function comCors(resp: Response, req: Request, env: Env): Response {
  const origem = req.headers.get("origin");
  if (origem && origens(env).includes(origem)) {
    const r = new Response(resp.body, resp);
    r.headers.set("Access-Control-Allow-Origin", origem);
    r.headers.append("Vary", "Origin");
    return r;
  }
  return resp;
}

function preflight(req: Request, env: Env): Response {
  const origem = req.headers.get("origin") ?? "";
  if (!origens(env).includes(origem)) return new Response("Disallowed CORS origin", { status: 400 });
  return new Response("OK", {
    status: 200,
    headers: {
      "Access-Control-Allow-Origin": origem,
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Access-Control-Allow-Headers": "Authorization, Content-Type",
      "Access-Control-Max-Age": "600",
      Vary: "Origin",
    },
  });
}

// ---------------------------------------------------------------------------------------------------------------
// Ajudantes
// ---------------------------------------------------------------------------------------------------------------
/** Lê o corpo com limite de 4 KB (mesmo sem Content-Length) e exige um objeto JSON. */
async function lerJson(req: Request): Promise<Record<string, unknown>> {
  const cl = req.headers.get("content-length") ?? "";
  if (/^\d+$/.test(cl) && Number(cl) > LIMITE_CORPO) throw new ErroApi(413, "corpo_grande");
  const partes: Uint8Array[] = [];
  let total = 0;
  const leitor = req.body?.getReader();
  if (leitor) {
    for (;;) {
      const { done, value } = await leitor.read();
      if (done) break;
      total += value.length;
      if (total > LIMITE_CORPO) throw new ErroApi(413, "corpo_grande");
      partes.push(value);
    }
  }
  const bytes = new Uint8Array(total);
  let pos = 0;
  for (const p of partes) { bytes.set(p, pos); pos += p.length; }
  let dados: unknown;
  try {
    dados = JSON.parse(new TextDecoder("utf-8", { fatal: true, ignoreBOM: false }).decode(bytes) || "null");
  } catch {
    throw new ErroApi(422, "campos_invalidos");
  }
  if (typeof dados !== "object" || dados === null || Array.isArray(dados)) throw new ErroApi(422, "campos_invalidos");
  return dados as Record<string, unknown>;
}

const idiomaDe = (d: Record<string, unknown>) => (d.idioma === "pt" || d.idioma === "en" ? d.idioma : "pt");
const bearer = (req: Request) => { const v = req.headers.get("authorization") ?? ""; return v.toLowerCase().startsWith("bearer ") ? v.slice(7).trim() : null; };
const iso = (d: Date) => d.toISOString().replace(/\.\d{3}Z$/, "Z");

// ---------------------------------------------------------------------------------------------------------------
// Validação de /api/identificar (regras da tabela do contrato)
// ---------------------------------------------------------------------------------------------------------------
// `empresa` é a "instituição" do formulário (empresa, escola, faculdade). Ela e o cargo são opcionais (D6).
export interface Contato { nome: string; empresa: string | null; cargo: string | null; email: string; idioma: string }

/** Respostas que significam "não tenho instituição/cargo". Ficam vazias (null) no banco. */
const SEM_INSTITUICAO = /^(n[aã]o tenho|nenhuma?|none|n\/?a|-+)$/i;
const textoCurto = (v: string) => { const s = v.trim(); return CONTROLE.test(s) ? "formato" : s.length < 2 || s.length > 80 ? "tamanho" : null; };

/** Devolve {contato, campos}. `campos` = {"campo": "motivo"} com motivos: obrigatorio, tipo, tamanho, formato. */
export function validarIdentificacao(d: Record<string, unknown>): { contato: Contato | null; campos: Record<string, string> } {
  const campos: Record<string, string> = {};
  const lido: Record<string, string | null> = {};
  const texto = (campo: string, fn: (v: string) => string | null) => {
    const v = d[campo];
    if (v === undefined) { campos[campo] = "obrigatorio"; return; }
    if (typeof v !== "string") { campos[campo] = "tipo"; return; }
    const erro = fn(v);
    if (erro) campos[campo] = erro; else lido[campo] = campo === "email" ? v.trim().toLowerCase() : v.trim();
  };
  texto("nome", textoCurto);
  for (const campo of ["empresa", "cargo"]) { // opcionais: ausente, null, vazio ou "não tenho" viram null
    const v = d[campo];
    if (v === undefined || v === null) { lido[campo] = null; continue; }
    if (typeof v !== "string") { campos[campo] = "tipo"; continue; }
    if (!v.trim() || SEM_INSTITUICAO.test(v.trim())) { lido[campo] = null; continue; }
    texto(campo, textoCurto);
  }
  texto("email", (v) => { const s = v.trim().toLowerCase(); return s.length > 120 ? "tamanho" : !EMAIL.test(s) || CONTROLE.test(s) ? "formato" : null; });
  texto("idioma", (v) => (v === "pt" || v === "en" ? null : "formato"));
  return Object.keys(campos).length ? { contato: null, campos } : { contato: lido as unknown as Contato, campos: {} };
}

/** Tira caracteres de controle e espaços repetidos. */
export const limparPerguntaDoVisitante = (t: string) => t.replace(/[\x00-\x1f\x7f]/g, " ").split(/\s+/).filter(Boolean).join(" ");

const MOTIVO_PARA_MENSAGEM: Record<string, string> = { contato_dia: "limite_contato", ip_dia: "limite_contato", ip_minuto: "limite_ritmo", global_dia: "limite_global" };

async function banco(env: Env, nome: string, parametros: unknown, f: typeof fetch) {
  return chamarBanco(env, nome, parametros, CONFIG.banco.tempoMaxS, f);
}

// ---------------------------------------------------------------------------------------------------------------
// Rotas
// ---------------------------------------------------------------------------------------------------------------
async function identificar(req: Request, env: Env, ctx: Contexto, dep: Dependencias): Promise<Response> {
  const dados = await lerJson(req);
  const idioma = idiomaDe(dados);
  const { contato, campos } = validarIdentificacao(dados);
  if (!contato) throw new ErroApi(422, "campos_invalidos", "campos_invalidos", idioma, { campos });
  if (dados.consentimento !== true || !(CONFIG.aviso.versoesAceitas as readonly string[]).includes(dados.versao_aviso as string)) {
    throw new ErroApi(422, "sem_consentimento", "sem_consentimento", idioma);
  }
  const lim = CONFIG.limites;
  const expira = iso(new Date(Date.now() + lim.tokenDias * 86_400_000));
  if (String(dados.site ?? "").trim()) return json({ token: gerarToken(), expira_em: expira }); // campo-isca: nada é gravado

  const token = gerarToken();
  let resultado: any;
  try {
    resultado = await banco(env, "identificar", {
      p_nome: contato.nome, p_empresa: contato.empresa, p_cargo: contato.cargo, p_email: contato.email, p_idioma: contato.idioma,
      p_versao_aviso: dados.versao_aviso, p_token_hash: await resumoDoToken(token), p_ip_hash: await resumoDoIp(ipDoPedido(req.headers), env.SAL_IP),
      p_validade_dias: lim.tokenDias, p_max_ip_dia: lim.identificacaoIpDia, p_max_global_dia: lim.identificacaoGlobalDia,
    }, dep.fetch);
  } catch (e) {
    if (e instanceof ErroBanco || e instanceof Error) throw new ErroApi(503, "indisponivel", "indisponivel", idioma);
    throw e;
  }
  if (!resultado?.ok) {
    throw new ErroApi(429, "limite", resultado?.motivo === "global_dia" ? "limite_global" : "limite_identificacao", idioma, { motivo: resultado?.motivo });
  }
  ctx.waitUntil(avisarIdentificacao(env, contato, !!resultado.novo, dep.fetch)); // não segura a resposta
  return json({ token, expira_em: expira });
}

/** Inscrição na newsletter (aviso de artigo novo por e-mail). Entra como NÃO confirmada: a confirmação é o primeiro e-mail
 *  que será enviado quando o envio estiver ligado (domínio verificado). */
async function assinar(req: Request, env: Env, _ctx: Contexto, dep: Dependencias): Promise<Response> {
  const dados = await lerJson(req);
  const idioma = idiomaDe(dados);
  const email = typeof dados.email === "string" ? dados.email.trim().toLowerCase() : "";
  if (email.length > 120 || !EMAIL.test(email) || CONTROLE.test(email)) {
    throw new ErroApi(422, "campos_invalidos", "campos_invalidos", idioma, { campos: { email: email ? "formato" : "obrigatorio" } });
  }
  if (dados.consentimento !== true || !(CONFIG.aviso.versoesNewsletter as readonly string[]).includes(dados.versao_aviso as string)) {
    throw new ErroApi(422, "sem_consentimento", "sem_consentimento", idioma);
  }
  if (String(dados.site ?? "").trim()) return json({ ok: true }); // campo-isca: responde sucesso e não grava nada
  const lim = CONFIG.limites;
  let r: any;
  try {
    r = await banco(env, "assinar_newsletter", {
      p_email: email, p_idioma: idioma, p_versao: dados.versao_aviso,
      p_ip_hash: await resumoDoIp(ipDoPedido(req.headers), env.SAL_IP),
      p_max_ip_dia: lim.newsletterIpDia, p_max_global_dia: lim.newsletterGlobalDia,
    }, dep.fetch);
  } catch {
    throw new ErroApi(503, "indisponivel", "indisponivel", idioma);
  }
  if (!r?.ok) throw new ErroApi(429, "limite", r?.motivo === "global_dia" ? "limite_global" : "limite_identificacao", idioma, { motivo: r?.motivo });
  return json({ ok: true });
}

async function chat(req: Request, env: Env, ctx: Contexto, dep: Dependencias): Promise<Response> {
  // 2) token presente e bem formado
  const token = bearer(req);
  if (!tokenBemFormado(token)) throw new ErroApi(401, "nao_identificado");
  // 3) corpo válido
  const dados = await lerJson(req);
  const idioma = idiomaDe(dados);
  const pergunta = typeof dados.pergunta === "string" ? limparPerguntaDoVisitante(dados.pergunta) : "";
  if (pergunta.length < 2 || pergunta.length > CONFIG.limites.perguntaMax || (dados.idioma !== "pt" && dados.idioma !== "en")) {
    throw new ErroApi(422, "campos_invalidos", "campos_invalidos", idioma);
  }
  // 4) sessão válida e limites, numa chamada só
  const lim = CONFIG.limites;
  let auth: any;
  try {
    auth = await banco(env, "autorizar_pergunta", {
      p_token_hash: await resumoDoToken(token as string), p_ip_hash: await resumoDoIp(ipDoPedido(req.headers), env.SAL_IP),
      p_max_contato_dia: lim.contatoDia, p_max_ip_min: lim.ipMinuto, p_max_ip_dia: lim.ipDia, p_max_global_dia: lim.globalDia,
    }, dep.fetch);
  } catch {
    throw new ErroApi(503, "indisponivel", "indisponivel", idioma);
  }
  if (!auth?.ok) {
    if (auth?.motivo === "nao_identificado") throw new ErroApi(401, "nao_identificado", "nao_identificado", idioma);
    throw new ErroApi(429, "limite", MOTIVO_PARA_MENSAGEM[auth?.motivo] ?? "limite_global", idioma, { motivo: auth?.motivo });
  }
  // aviso de cota (D32): no instante em que o uso do dia cruza a porcentagem do teto
  const limiarCota = Math.ceil((lim.globalDia * lim.avisoGlobalPct) / 100);
  if (auth.global_usadas === limiarCota) ctx.waitUntil(avisarCota(env, auth.global_usadas, lim.globalDia, lim.avisoGlobalPct, dep.fetch));

  // 5 a 14) o fluxo completo (nenhuma exceção escapa dele)
  const r = await responder(pergunta, idioma, dep.deps ?? depsPadrao(env, dep.fetch));
  // 15) registro (sempre; falha no registro não derruba a resposta e não atrasa a resposta)
  ctx.waitUntil(
    banco(env, "registrar_pergunta", { p: {
      contato_id: auth.contato_id, sessao_id: auth.sessao_id, idioma: r.idioma, pergunta, situacao: r.situacao, resposta: r.resposta,
      fontes: r.fontesExibidas, trechos: r.trechos, similaridade_max: r.semelhancaMax, ms_total: r.ms, ms_embedding: r.msEmbedding,
      ms_busca: r.msBusca, ms_llm: r.msLlm, tokens_entrada: r.tokensEntrada, tokens_saida: r.tokensSaida, modelo: r.modelo, versao_regras: r.versaoRegras,
    } }, dep.fetch).catch(() => console.warn("registro da pergunta falhou")),
  );
  return json({ situacao: r.situacao, resposta: r.resposta, fontes: r.situacao === "respondida" ? r.fontesExibidas : [], restantes: auth.restantes ?? 0 });
}

/** Tarefa diária: limpeza e manter o Supabase em uso. Usada pelo Cron Trigger e pela rota /api/manutencao. */
export async function manutencaoDiaria(env: Env, f: typeof fetch = fetch) {
  return (await chamarBanco(env, "manutencao", {}, CONFIG.banco.tempoMaxS, f)) ?? {};
}

async function manutencao(req: Request, env: Env, _ctx: Contexto, dep: Dependencias): Promise<Response> {
  const segredo = env.CRON_SECRET;
  if (!segredo || !iguaisEmTempoConstante(bearer(req) ?? "", segredo)) throw new ErroApi(401, "nao_identificado");
  try {
    return json({ ok: true, ...(await manutencaoDiaria(env, dep.fetch)) });
  } catch {
    throw new ErroApi(503, "indisponivel");
  }
}

// ---------------------------------------------------------------------------------------------------------------
// Entrada
// ---------------------------------------------------------------------------------------------------------------
export async function tratar(req: Request, env: Env, ctx: Contexto, dep: Dependencias = { fetch }): Promise<Response> {
  const url = new URL(req.url);
  try {
    if (req.method === "OPTIONS" && req.headers.has("origin") && req.headers.has("access-control-request-method")) return preflight(req, env);
    const metodo = ROTAS[url.pathname];
    if (!metodo) throw new ErroApi(404, "nao_encontrado");
    if (req.method !== metodo) throw new ErroApi(405, "metodo_nao_permitido");
    let resp: Response;
    if (url.pathname === "/api/saude") resp = json({ ok: true, versao: VERSAO_API });
    else if (url.pathname === "/api/identificar") resp = await identificar(req, env, ctx, dep);
    else if (url.pathname === "/api/assinar") resp = await assinar(req, env, ctx, dep);
    else if (url.pathname === "/api/chat") resp = await chat(req, env, ctx, dep);
    else resp = await manutencao(req, env, ctx, dep);
    return comCors(resp, req, env);
  } catch (e) {
    if (e instanceof ErroApi) return comCors(erroResposta(e.status, e.codigo, e.chave, e.idioma, e.extra), req, env);
    console.error("erro inesperado:", (e as Error)?.name); // só o tipo: nada de rastro nem de dados
    return comCors(erroResposta(500, "erro_interno", "erro"), req, env);
  }
}
