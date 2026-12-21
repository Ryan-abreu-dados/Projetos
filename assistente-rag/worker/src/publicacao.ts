// Publicação programada de artigos: o site é estático, então um artigo com data futura só entra no ar quando o site
// é reconstruído depois dessa data. O Cron Trigger diário chama o gatilho de deploy do Cloudflare Pages (URL secreta
// em DEPLOY_HOOK_URL). Sem o segredo, não faz nada.
import type { Env } from "./config";

export async function publicarSite(env: Env, f: typeof fetch = fetch): Promise<{ publicacao: string }> {
  if (!env.DEPLOY_HOOK_URL) return { publicacao: "sem_gatilho" };
  try {
    const r = await f(env.DEPLOY_HOOK_URL, { method: "POST", signal: AbortSignal.timeout(8000) });
    return { publicacao: r.ok ? "disparada" : `erro_http_${r.status}` };
  } catch (e) {
    return { publicacao: `falhou_${(e as Error).name}` };
  }
}
