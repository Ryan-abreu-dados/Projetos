// Ponto de entrada do Cloudflare Worker.
import { manutencaoDiaria, tratar } from "./api";
import type { Env } from "./config";

export default {
  async fetch(request: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
    return tratar(request, env, ctx);
  },
  // Cron Trigger (wrangler.toml): uma vez por dia. Mantém o Supabase em uso e faz a limpeza.
  async scheduled(_evento: ScheduledController, env: Env, ctx: ExecutionContext): Promise<void> {
    ctx.waitUntil(
      manutencaoDiaria(env)
        .then((r) => console.log("manutenção diária:", JSON.stringify(r)))
        .catch((e) => console.error("manutenção diária falhou:", (e as Error).name)),
    );
  },
} satisfies ExportedHandler<Env>;
