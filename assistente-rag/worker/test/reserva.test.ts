// Plano B da geração: quando os dois modelos do Gemini falham de forma passageira (ex.: cota 429), usa o Workers AI.
import { describe, expect, it, vi } from "vitest";
import { gerarResposta } from "../src/gemini";

const env = (ai?: unknown) => ({ GEMINI_API_KEY: "x", SUPABASE_SECRET_KEY: "x", SAL_IP: "x", CRON_SECRET: "x", AI: ai }) as any;
const falha429 = (async () => new Response("{}", { status: 429 })) as unknown as typeof fetch;
const JSON_OK = '{"situacao":"respondida","resposta":"Barueri.","fontes":["x"]}';

describe("plano B (Workers AI)", () => {
  it("usa o Workers AI quando os dois modelos do Gemini dão 429", async () => {
    const run = vi.fn(async () => ({ choices: [{ message: { content: ` ${JSON_OK} ` } }], usage: { prompt_tokens: 10, completion_tokens: 5 } }));
    const r = await gerarResposta(env({ run }), "instruções", "entrada", falha429);
    expect(r.bruto).toBe(JSON_OK);
    expect(r.modeloUsado).toContain("@cf/");
    expect(run).toHaveBeenCalledTimes(1);
    const corpo = (run.mock.calls[0] as any)[1];
    expect(corpo.messages[0].content).toContain("SOMENTE um objeto JSON");
    expect(corpo.response_format).toBeUndefined(); // com response_format o modelo corta o JSON
  });
  it("não chama o Workers AI se o Gemini respondeu", async () => {
    const ok = (async () => new Response(JSON.stringify({ steps: [{ type: "model_output", content: [{ type: "text", text: JSON_OK }] }], usage: {} }))) as unknown as typeof fetch;
    const run = vi.fn();
    const r = await gerarResposta(env({ run }), "i", "e", ok);
    expect(r.bruto).toBe(JSON_OK);
    expect(run).not.toHaveBeenCalled();
  });
  it("sem o binding, ou se o plano B também falha, devolve o erro original do Gemini", async () => {
    await expect(gerarResposta(env(undefined), "i", "e", falha429)).rejects.toMatchObject({ status: 429 });
    const run = vi.fn(async () => { throw new Error("cota"); });
    await expect(gerarResposta(env({ run }), "i", "e", falha429)).rejects.toMatchObject({ status: 429 });
  });
  it("não usa o plano B em erro permanente (400/401/403)", async () => {
    const run = vi.fn();
    const f403 = (async () => new Response("{}", { status: 403 })) as unknown as typeof fetch;
    await expect(gerarResposta(env({ run }), "i", "e", f403)).rejects.toMatchObject({ status: 403 });
    expect(run).not.toHaveBeenCalled();
  });
});
