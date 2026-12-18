// Identidade do visitante: token da sessão e resumo (hash) do IP. Nunca guardamos o IP, nem o token. Porte de identidade.py.
// - O token é sorteado no servidor e entregue ao navegador UMA vez. O banco guarda só o resumo SHA-256 dele.
// - O IP vira HMAC-SHA256(ip|data, SAL_IP): serve para limitar abusos, muda a cada dia e não volta ao IP original.
// Os resumos são IDÊNTICOS aos da versão em Python (um teste confere), então as duas versões convivem no mesmo banco.
export const TAMANHO_TOKEN = 43; // 32 bytes em base64url, sem preenchimento

const hex = (buf: ArrayBuffer) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
const bytes = (s: string) => new TextEncoder().encode(s);

export function gerarToken(): string {
  const b = crypto.getRandomValues(new Uint8Array(32));
  return btoa(String.fromCharCode(...b)).replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/, "");
}

export async function resumoDoToken(token: string): Promise<string> {
  return hex(await crypto.subtle.digest("SHA-256", bytes(token)));
}

/** Confere o formato antes de gastar uma chamada ao banco. */
export const tokenBemFormado = (token: string | null | undefined): boolean => !!token && token.length === TAMANHO_TOKEN && /^[A-Za-z0-9_-]+$/.test(token);

/** Na Cloudflare, `cf-connecting-ip` é o IP real do visitante e não pode ser forjado por quem chama. */
export function ipDoPedido(h: Headers): string {
  // Sem fallback para X-Forwarded-For: quem chama controla esse cabeçalho e poderia trocar de "IP" a cada pedido para
  // fugir dos limites. Sem o cabeçalho da Cloudflare (não acontece em produção), todos caem no mesmo balde.
  return h.get("cf-connecting-ip")?.trim() || "desconhecido";
}

export function hoje(agora = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo" }).format(agora); // AAAA-MM-DD
}

export async function resumoDoIp(ip: string, sal: string | undefined, data: string = hoje()): Promise<string> {
  if (!sal) throw new Error("SAL_IP não configurado");
  const chave = await crypto.subtle.importKey("raw", bytes(sal), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return hex(await crypto.subtle.sign("HMAC", chave, bytes(`${ip}|${data}`)));
}

/** Comparação em tempo constante (não vaza, pelo tempo, quantas letras do segredo estavam certas). */
export function iguaisEmTempoConstante(a: string, b: string): boolean {
  const x = bytes(a), y = bytes(b);
  let dif = x.length ^ y.length;
  for (let i = 0; i < Math.max(x.length, y.length); i++) dif |= (x[i] ?? 0) ^ (y[i] ?? 0);
  return dif === 0;
}
