import { describe, expect, it, vi } from "vitest";
import { enviar } from "../src/aviso";

const base = { GEMINI_API_KEY: "x", SUPABASE_SECRET_KEY: "x", SAL_IP: "x", CRON_SECRET: "x" };

describe("aviso por e-mail", () => {
  it("usa a Cloudflare quando o binding existe", async () => {
    const send = vi.fn(async () => ({}));
    const f = vi.fn();
    expect(await enviar({ ...base, EMAIL: { send } } as any, "assunto", "texto", f as any)).toBe(true);
    expect(send).toHaveBeenCalledOnce();
    expect((send.mock.calls[0] as any)[0]).toMatchObject({ subject: "assunto", text: "texto" });
    expect(f).not.toHaveBeenCalled();
  });
  it("cai para o Resend se a Cloudflare falhar e houver chave", async () => {
    const send = vi.fn(async () => { throw new Error("falhou"); });
    const f = vi.fn(async () => new Response("{}", { status: 200 }));
    expect(await enviar({ ...base, EMAIL: { send }, RESEND_API_KEY: "k" } as any, "a", "t", f as any)).toBe(true);
    expect(f).toHaveBeenCalledOnce();
  });
  it("não envia nada sem binding nem chave, e não lança erro", async () => {
    expect(await enviar(base as any, "a", "t", vi.fn() as any)).toBe(false);
  });
});
