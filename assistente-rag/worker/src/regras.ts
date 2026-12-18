// Regras e mensagens fixas: os MESMOS arquivos JSON que a versão em Python usa (config/regras.json e mensagens.json).
import mensagensJson from "../../config/mensagens.json";
import regrasJson from "../../config/regras.json";
import { CONFIG } from "./config";

export const regras = regrasJson as {
  saudacoes: string[];
  injecao: string[];
  temas_bloqueados: Record<string, string[]>;
  tema_para_mensagem: Record<string, string>;
  mensagem_tema_padrao: string;
  links_permitidos: string[];
};

const mensagens = mensagensJson as unknown as Record<string, { pt: string; en: string }>;

/** Texto fixo no idioma pedido, com {email} e {linkedin} preenchidos. Idioma desconhecido cai em português. */
export function mensagem(chave: string, idioma: string): string {
  const texto = mensagens[chave]?.[idioma === "en" ? "en" : "pt"];
  if (texto === undefined) throw new Error(`mensagem desconhecida: ${chave}`);
  return texto.replaceAll("{email}", CONFIG.contato.email).replaceAll("{linkedin}", CONFIG.contato.linkedin);
}
