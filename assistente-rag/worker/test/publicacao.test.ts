import { describe, expect, it, vi } from "vitest";
import { publicarSite } from "../src/publicacao";

const env = (url?: string) => ({ GEMINI_API_KEY: "x", SUPABASE_SECRET_KEY: "x", SAL_IP: "x", CRON_SECRET: "x", DEPLOY_HOOK_URL: url }) as any;

describe("publicação programada", () => {
  it("não faz nada sem o gatilho", async () => {
    const f = vi.fn();
    expect(await publicarSite(env(), f as any)).toEqual({ publicacao: "sem_gatilho" });
    expect(f).not.toHaveBeenCalled();
  });
  it("chama o gatilho com POST", async () => {
    const f = vi.fn(async () => new Response("{}", { status: 200 }));
    expect(await publicarSite(env("https://exemplo.test/hook"), f as any)).toEqual({ publicacao: "disparada" });
    expect((f.mock.calls[0] as any)[1].method).toBe("POST");
  });
  it("registra erro de HTTP e falha de rede sem lançar exceção", async () => {
    expect(await publicarSite(env("https://exemplo.test/hook"), (async () => new Response("", { status: 500 })) as any)).toEqual({ publicacao: "erro_http_500" });
    const r = await publicarSite(env("https://exemplo.test/hook"), (async () => { throw new Error("rede"); }) as any);
    expect(r.publicacao).toMatch(/^falhou_/);
  });
});
