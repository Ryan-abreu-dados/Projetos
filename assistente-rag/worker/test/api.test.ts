// Testes da API do Worker com banco, Gemini e Resend falsos (nenhuma chamada de rede de verdade).
import { describe, expect, it, vi } from "vitest";
import { tratar } from "../src/api";
import type { Env } from "../src/config";
import type { Deps } from "../src/fluxo";

const TOKEN = "A".repeat(43);
const env: Env = { GEMINI_API_KEY: "g", SUPABASE_SECRET_KEY: "s", SAL_IP: "sal", CRON_SECRET: "segredo", ORIGENS_PERMITIDAS: "https://site.exemplo" };
const ctx = () => { const p: Promise<unknown>[] = []; return { waitUntil: (x: Promise<unknown>) => { p.push(x); }, tudo: () => Promise.all(p) }; };

/** Banco falso: responde por nome da função SQL. */
function bancoFalso(respostas: Record<string, unknown>) {
  const chamadas: { nome: string; corpo: any; cab: any }[] = [];
  const f = (async (url: string, init: RequestInit) => {
    const nome = String(url).split("/rpc/")[1];
    chamadas.push({ nome, corpo: JSON.parse(String(init.body)), cab: init.headers });
    if (!(nome in respostas)) return new Response("{}", { status: 404 });
    return new Response(JSON.stringify(respostas[nome]), { status: 200 });
  }) as unknown as typeof fetch;
  return { f, chamadas };
}

const deps: Deps = {
  embed: async () => [0.1],
  buscar: async () => [],
  gerar: async () => { throw new Error("não deveria chamar o Gemini"); },
};
const pedido = (caminho: string, metodo = "GET", corpo?: unknown, cab: Record<string, string> = {}) =>
  new Request(`https://api.exemplo${caminho}`, { method: metodo, headers: { "content-type": "application/json", ...cab }, body: corpo === undefined ? undefined : typeof corpo === "string" ? corpo : JSON.stringify(corpo) });
const valido = { nome: "Ana Souza", empresa: "Acme", cargo: "Recrutadora", email: "ana@acme.com", idioma: "pt", consentimento: true, versao_aviso: "2026-11-v1" };

describe("segurança", () => {
  it("toda resposta leva cabeçalhos de segurança e não vai para o cache", async () => {
    for (const r of [await tratar(pedido("/api/saude"), env, ctx()), await tratar(pedido("/nada"), env, ctx())]) {
      expect(r.headers.get("x-content-type-options")).toBe("nosniff");
      expect(r.headers.get("cache-control")).toBe("no-store");
      expect(r.headers.get("content-security-policy")).toContain("default-src 'none'");
    }
  });
  it("nome, instituição e cargo com < ou > são recusados", async () => {
    const { f, chamadas } = bancoFalso({ identificar: { ok: true, novo: true } });
    const r = await tratar(pedido("/api/identificar", "POST", { ...valido, nome: "<img src=x onerror=alert(1)>", empresa: "A<b>", cargo: "x>y" }), env, ctx(), { fetch: f });
    expect(r.status).toBe(422);
    expect((await r.json() as any).campos).toEqual({ nome: "formato", empresa: "formato", cargo: "formato" });
    expect(chamadas).toHaveLength(0);
  });
  it("X-Forwarded-For forjado não muda o IP usado nos limites", async () => {
    const { f, chamadas } = bancoFalso({ identificar: { ok: true, novo: true } });
    for (const xff of ["1.1.1.1", "2.2.2.2"]) {
      await tratar(pedido("/api/identificar", "POST", valido, { "x-forwarded-for": xff }), env, ctx(), { fetch: f });
    }
    expect(chamadas[0].corpo.p_ip_hash).toBe(chamadas[1].corpo.p_ip_hash);
  });
});

describe("rotas básicas", () => {
  it("saúde", async () => {
    const r = await tratar(pedido("/api/saude"), env, ctx());
    expect(r.status).toBe(200);
    expect((await r.json() as any).ok).toBe(true);
  });
  it("404 e 405 no formato de erro", async () => {
    expect((await tratar(pedido("/nada"), env, ctx())).status).toBe(404);
    const r = await tratar(pedido("/api/chat"), env, ctx());
    expect(r.status).toBe(405);
    expect(Object.keys(await r.json() as object).sort()).toEqual(["erro", "mensagem"]);
  });
  it("CORS: origem permitida recebe o cabeçalho, outra não", async () => {
    const ok = await tratar(pedido("/api/saude", "GET", undefined, { origin: "https://site.exemplo" }), env, ctx());
    expect(ok.headers.get("access-control-allow-origin")).toBe("https://site.exemplo");
    const ruim = await tratar(pedido("/api/saude", "GET", undefined, { origin: "https://mau.com" }), env, ctx());
    expect(ruim.headers.get("access-control-allow-origin")).toBeNull();
    const pre = await tratar(pedido("/api/chat", "OPTIONS", undefined, { origin: "https://site.exemplo", "access-control-request-method": "POST" }), env, ctx());
    expect(pre.status).toBe(200);
    const preRuim = await tratar(pedido("/api/chat", "OPTIONS", undefined, { origin: "https://mau.com", "access-control-request-method": "POST" }), env, ctx());
    expect(preRuim.status).toBe(400);
  });
});

describe("/api/identificar", () => {
  it("cria o contato, devolve token e manda a chave no cabeçalho apikey", async () => {
    const { f, chamadas } = bancoFalso({ identificar: { ok: true, novo: true } });
    const c = ctx();
    const r = await tratar(pedido("/api/identificar", "POST", valido, { "cf-connecting-ip": "203.0.113.7" }), env, c, { fetch: f });
    expect(r.status).toBe(200);
    const j = await r.json() as any;
    expect(j.token).toHaveLength(43);
    expect(chamadas[0].cab.apikey).toBe("s");
    expect(JSON.stringify(chamadas[0].corpo)).not.toContain(j.token); // só o resumo vai ao banco
    expect(JSON.stringify(chamadas[0].corpo)).not.toContain("203.0.113.7");
    await c.tudo();
  });
  it("422 sem consentimento e com campos inválidos", async () => {
    const { f } = bancoFalso({});
    const a = await tratar(pedido("/api/identificar", "POST", { ...valido, consentimento: false }), env, ctx(), { fetch: f });
    expect(a.status).toBe(422);
    expect((await a.json() as any).erro).toBe("sem_consentimento");
    const b = await tratar(pedido("/api/identificar", "POST", { ...valido, email: "ruim", nome: "A" }), env, ctx(), { fetch: f });
    expect(b.status).toBe(422);
    const j = await b.json() as any;
    expect(j.campos.email).toBe("formato");
    expect(j.campos.nome).toBe("tamanho");
  });
  it("instituição e cargo são opcionais (ausentes, vazios ou 'não tenho' viram null)", async () => {
    for (const extra of [{ empresa: undefined, cargo: undefined }, { empresa: "", cargo: "  " }, { empresa: "Não tenho", cargo: null }]) {
      const { f, chamadas } = bancoFalso({ identificar: { ok: true, novo: true } });
      const r = await tratar(pedido("/api/identificar", "POST", { ...valido, ...extra }), env, ctx(), { fetch: f });
      expect(r.status).toBe(200);
      expect(chamadas[0].corpo.p_empresa).toBeNull();
      expect(chamadas[0].corpo.p_cargo).toBeNull();
    }
  });
  it("instituição curta demais ou de tipo errado, e nome ausente, dão 422", async () => {
    const { f } = bancoFalso({});
    const a = await tratar(pedido("/api/identificar", "POST", { ...valido, empresa: "X", cargo: 5 }), env, ctx(), { fetch: f });
    expect((await a.json() as any).campos).toEqual({ empresa: "tamanho", cargo: "tipo" });
    const { nome: _n, ...semNome } = valido;
    const b = await tratar(pedido("/api/identificar", "POST", semNome), env, ctx(), { fetch: f });
    expect((await b.json() as any).campos).toEqual({ nome: "obrigatorio" });
  });
  it("campo-isca: responde como sucesso e não grava nada", async () => {
    const { f, chamadas } = bancoFalso({ identificar: { ok: true } });
    const r = await tratar(pedido("/api/identificar", "POST", { ...valido, site: "http://spam" }), env, ctx(), { fetch: f });
    expect(r.status).toBe(200);
    expect(chamadas).toHaveLength(0);
  });
  it("429 quando o banco recusa e 503 quando cai", async () => {
    const { f } = bancoFalso({ identificar: { ok: false, motivo: "ip_dia" } });
    expect((await tratar(pedido("/api/identificar", "POST", valido), env, ctx(), { fetch: f })).status).toBe(429);
    const cai = (async () => { throw new Error("rede"); }) as unknown as typeof fetch;
    expect((await tratar(pedido("/api/identificar", "POST", valido), env, ctx(), { fetch: cai })).status).toBe(503);
  });
  it("413 com corpo grande e 422 com JSON ruim", async () => {
    const grande = await tratar(pedido("/api/identificar", "POST", "x".repeat(5000)), env, ctx());
    expect(grande.status).toBe(413);
    const ruim = await tratar(pedido("/api/identificar", "POST", "{nao é json"), env, ctx());
    expect(ruim.status).toBe(422);
  });
});

describe("/api/assinar (newsletter)", () => {
  const ok = { email: "  Ana@Exemplo.COM ", idioma: "pt", consentimento: true, versao_aviso: "2026-12-v1" };
  it("grava o e-mail em minúsculas, com o IP só em resumo", async () => {
    const { f, chamadas } = bancoFalso({ assinar_newsletter: { ok: true, novo: true } });
    const r = await tratar(pedido("/api/assinar", "POST", ok, { "cf-connecting-ip": "203.0.113.7" }), env, ctx(), { fetch: f });
    expect(r.status).toBe(200);
    expect(chamadas[0].corpo.p_email).toBe("ana@exemplo.com");
    expect(JSON.stringify(chamadas[0].corpo)).not.toContain("203.0.113.7");
  });
  it("recusa e-mail ruim e falta de consentimento", async () => {
    const { f, chamadas } = bancoFalso({ assinar_newsletter: { ok: true } });
    expect((await tratar(pedido("/api/assinar", "POST", { ...ok, email: "sem-arroba" }), env, ctx(), { fetch: f })).status).toBe(422);
    expect((await tratar(pedido("/api/assinar", "POST", { ...ok, email: "a@b.com\nBcc: x@y.com" }), env, ctx(), { fetch: f })).status).toBe(422);
    expect((await tratar(pedido("/api/assinar", "POST", { ...ok, consentimento: false }), env, ctx(), { fetch: f })).status).toBe(422);
    expect((await tratar(pedido("/api/assinar", "POST", { ...ok, versao_aviso: "2026-11-v1" }), env, ctx(), { fetch: f })).status).toBe(422);
    expect(chamadas).toHaveLength(0);
  });
  it("campo-isca: sucesso falso e nada gravado", async () => {
    const { f, chamadas } = bancoFalso({ assinar_newsletter: { ok: true } });
    const r = await tratar(pedido("/api/assinar", "POST", { ...ok, site: "http://spam" }), env, ctx(), { fetch: f });
    expect(r.status).toBe(200);
    expect(chamadas).toHaveLength(0);
  });
  it("429 no limite e 503 se o banco cair", async () => {
    const lim = bancoFalso({ assinar_newsletter: { ok: false, motivo: "ip_dia" } });
    expect((await tratar(pedido("/api/assinar", "POST", ok), env, ctx(), { fetch: lim.f })).status).toBe(429);
    const cai = (async () => { throw new Error("rede"); }) as unknown as typeof fetch;
    expect((await tratar(pedido("/api/assinar", "POST", ok), env, ctx(), { fetch: cai })).status).toBe(503);
  });
});

describe("/api/chat", () => {
  const auth = { Authorization: `Bearer ${TOKEN}` };
  it("401 sem token ou com token malformado", async () => {
    expect((await tratar(pedido("/api/chat", "POST", { pergunta: "oi", idioma: "pt" }), env, ctx())).status).toBe(401);
    expect((await tratar(pedido("/api/chat", "POST", { pergunta: "oi", idioma: "pt" }, { Authorization: "Bearer curto" }), env, ctx())).status).toBe(401);
  });
  it("422 com pergunta vazia ou longa demais", async () => {
    const { f } = bancoFalso({});
    expect((await tratar(pedido("/api/chat", "POST", { pergunta: " ", idioma: "pt" }, auth), env, ctx(), { fetch: f, deps })).status).toBe(422);
    expect((await tratar(pedido("/api/chat", "POST", { pergunta: "a".repeat(501), idioma: "pt" }, auth), env, ctx(), { fetch: f, deps })).status).toBe(422);
  });
  it("429 por ritmo, 401 se a sessão não existe", async () => {
    const a = bancoFalso({ autorizar_pergunta: { ok: false, motivo: "ip_minuto" } });
    const r = await tratar(pedido("/api/chat", "POST", { pergunta: "Onde o Ryan mora?", idioma: "pt" }, auth), env, ctx(), { fetch: a.f, deps });
    expect(r.status).toBe(429);
    expect((await r.json() as any).motivo).toBe("ip_minuto");
    const b = bancoFalso({ autorizar_pergunta: { ok: false, motivo: "nao_identificado" } });
    expect((await tratar(pedido("/api/chat", "POST", { pergunta: "Onde o Ryan mora?", idioma: "pt" }, auth), env, ctx(), { fetch: b.f, deps })).status).toBe(401);
  });
  it("pergunta de tema bloqueado: mensagem fixa, sem Gemini, registrada", async () => {
    const { f, chamadas } = bancoFalso({ autorizar_pergunta: { ok: true, contato_id: 1, sessao_id: 2, restantes: 9, global_usadas: 1 }, registrar_pergunta: {} });
    const c = ctx();
    const r = await tratar(pedido("/api/chat", "POST", { pergunta: "Qual é o seu CPF?", idioma: "pt" }, auth), env, c, { fetch: f, deps });
    expect(r.status).toBe(200);
    const j = await r.json() as any;
    expect(j.fontes).toEqual([]);
    expect(j.restantes).toBe(9);
    expect(j.situacao).not.toBe("respondida");
    await c.tudo();
    expect(chamadas.map((x) => x.nome)).toEqual(["autorizar_pergunta", "registrar_pergunta"]);
  });
  it("aviso de cota: e-mail só no instante em que o uso cruza 80%", async () => {
    const enviados: string[] = [];
    const resend = async (url: string) => { enviados.push(url); return new Response("{}", { status: 200 }); };
    const mk = (usadas: number) => (async (url: string, init: RequestInit) =>
      String(url).includes("resend") ? resend(String(url)) :
      new Response(JSON.stringify(String(url).includes("autorizar") ? { ok: true, contato_id: 1, sessao_id: 2, restantes: 1, global_usadas: usadas } : {}), { status: 200 })) as unknown as typeof fetch;
    const e2 = { ...env, RESEND_API_KEY: "r" };
    for (const [usadas, esperado] of [[239, 0], [240, 1], [241, 0]] as const) {
      enviados.length = 0;
      const c = ctx();
      await tratar(pedido("/api/chat", "POST", { pergunta: "Qual é o seu CPF?", idioma: "pt" }, auth), e2, c, { fetch: mk(usadas), deps });
      await c.tudo();
      expect(enviados.length).toBe(esperado);
    }
  });
});

describe("/api/manutencao", () => {
  it("exige o segredo e roda a função do banco", async () => {
    const { f } = bancoFalso({ manutencao: { apagados: 0 } });
    expect((await tratar(pedido("/api/manutencao"), env, ctx(), { fetch: f })).status).toBe(401);
    expect((await tratar(pedido("/api/manutencao", "GET", undefined, { Authorization: "Bearer errado" }), env, ctx(), { fetch: f })).status).toBe(401);
    const r = await tratar(pedido("/api/manutencao", "GET", undefined, { Authorization: "Bearer segredo" }), env, ctx(), { fetch: f });
    expect(r.status).toBe(200);
    expect((await r.json() as any).ok).toBe(true);
  });
});
