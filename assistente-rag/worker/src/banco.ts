// Cliente do Supabase: chama as FUNÇÕES SQL por HTTPS (POST /rest/v1/rpc/<nome>). Nunca lê tabela direto. Porte de banco.py.
// A chave secreta (sb_secret_...) vai no cabeçalho `apikey`, NÃO em `Authorization: Bearer` (as chaves novas não são
// JWT). Ela vale como o papel service_role e ignora o RLS. Só pode existir no Worker. Nunca no navegador, nem no git.
import { CONFIG, type Env } from "./config";

export class ErroBanco extends Error {}

export async function chamarBanco(env: Env, nome: string, parametros: unknown = {}, tempoS: number = CONFIG.banco.tempoMaxS, f: typeof fetch = fetch): Promise<any> {
  if (!env.SUPABASE_SECRET_KEY) throw new ErroBanco(`${nome}: chave secreta ausente`);
  const url = `${(env.SUPABASE_URL || CONFIG.banco.url).replace(/\/+$/, "")}/rest/v1/rpc/${nome}`;
  let r: Response | null = null;
  for (const tentativa of [1, 2]) { // uma nova tentativa em erro de rede ou de servidor (5xx)
    try {
      r = await f(url, {
        method: "POST",
        headers: { apikey: env.SUPABASE_SECRET_KEY, "Content-Type": "application/json" },
        body: JSON.stringify(parametros),
        signal: AbortSignal.timeout(tempoS * 1000),
      });
    } catch (e) {
      if (tentativa === 1) continue;
      throw new ErroBanco(`${nome}: ${(e as Error).name}`);
    }
    if (r.status >= 500 && tentativa === 1) continue;
    break;
  }
  if (!r) throw new ErroBanco(`${nome}: sem resposta`);
  if (r.status >= 400) {
    let detalhe = "";
    try { detalhe = ((await r.json()) as { message?: string }).message ?? ""; } catch { /* sem JSON */ }
    throw new ErroBanco(`${nome}: HTTP ${r.status} ${detalhe}`.trim());
  }
  const texto = await r.text();
  return texto ? JSON.parse(texto) : null;
}

export interface LinhaBusca {
  id: number;
  documento_id: string;
  secao: string;
  texto: string;
  rotulo_fonte: string;
  url: string | null;
  similaridade: number;
}

export const buscarTrechosVetor = (env: Env, embedding: number[], idioma: string, limite: number = CONFIG.busca.trechos, f: typeof fetch = fetch): Promise<LinhaBusca[]> =>
  chamarBanco(env, "buscar_trechos_vetor", { p_embedding: embedding, p_idioma: idioma, p_limite: limite }, CONFIG.banco.tempoMaxS, f).then((x) => x ?? []);
