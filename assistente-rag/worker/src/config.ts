// Valores do config/config.toml. Um teste (test/config.test.ts) confere que este arquivo e o .toml dizem a mesma coisa.
// Para mudar um número, mude os DOIS.

export const CONFIG = {
  versaoRegras: "1",
  modelos: {
    resposta: "gemini-3.5-flash-lite",
    respostaAlternativo: "gemini-3.1-flash-lite", // usado só quando o principal falha de um jeito passageiro
    respostaReserva: "@cf/google/gemma-4-26b-a4b-it", // plano B gratuito (Workers AI), só quando os dois do Gemini falham
    embedding: "gemini-embedding-2",
    dimensoes: 768,
    raciocinio: "minimal",
    maxTokensSaida: 250,
    tempoMaxS: 8, // geração
    tempoEmbeddingS: 6,
  },
  busca: { trechos: 5, limiarSimilaridade: 0.68 },
  limites: {
    perguntaMax: 500,
    contatoDia: 10,
    ipMinuto: 5,
    ipDia: 30,
    globalDia: 300,
    identificacaoIpDia: 5,
    identificacaoGlobalDia: 200,
    tokenDias: 7,
    respostaMax: 600,
    avisoGlobalPct: 80,
    newsletterIpDia: 5,
    newsletterGlobalDia: 200,
  },
  aviso: { versoesAceitas: ["2026-11-v1"], versoesNewsletter: ["2026-12-v1"] },
  contato: {
    email: "ryanabreu131065@gmail.com",
    linkedin: "https://www.linkedin.com/in/ryan-abreu-da-silva",
    github: "https://github.com/ryan-abreu-dados",
  },
  banco: { url: "https://ianiyjxjxfafsofvuuto.supabase.co", tempoMaxS: 5 },
} as const;

/** Variáveis e segredos do Worker (wrangler.toml e painel da Cloudflare). */
export interface Env {
  GEMINI_API_KEY: string;
  SUPABASE_URL?: string;
  SUPABASE_SECRET_KEY: string;
  SAL_IP: string;
  CRON_SECRET: string;
  ORIGENS_PERMITIDAS?: string;
  RESEND_API_KEY?: string;
  EMAIL?: { send(msg: { from: string; to: string; subject: string; text: string }): Promise<unknown> }; // Cloudflare Email Sending
  DEPLOY_HOOK_URL?: string; // gatilho de deploy do Pages (secreto): publica os artigos programados
  EMAIL_AVISO?: string;
  AI?: { run(modelo: string, entrada: unknown): Promise<any> }; // Workers AI (plano B da geração)
}
