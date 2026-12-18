// Detecção simples de português ou inglês, por palavras comuns. Empate: usa o idioma da página. Porte de idioma.py.
import { normalizar } from "./filtros";

const PALAVRAS_PT = new Set([
  "de", "que", "ele", "ela", "qual", "quais", "como", "quando", "onde", "porque", "voce", "tem", "trabalha",
  "trabalhou", "ja", "uma", "um", "para", "com", "nao", "sim", "em", "os", "as", "do", "da", "dos", "das",
  "foi", "esta", "sao", "pode", "fala", "faz", "fez", "usa", "mora", "quer", "seu", "sua", "dele", "agora",
  "ainda", "muito", "ola", "oi", "quem", "qual", "projeto", "projetos", "experiencia", "formacao",
]);
const PALAVRAS_EN = new Set([
  "the", "is", "are", "what", "does", "did", "he", "his", "how", "when", "where", "you", "have", "has",
  "with", "work", "works", "worked", "any", "of", "and", "in", "to", "who", "which", "can", "could", "was",
  "ryan's", "about", "tell", "me", "currently", "ever", "his", "from", "much", "many", "live", "speak",
  "hi", "hello", "hey", "project", "projects", "experience", "education",
]);

export function detectarIdioma(pergunta: string, idiomaPagina = "pt"): "pt" | "en" {
  const palavras = normalizar(pergunta).match(/[a-z']+/g) ?? [];
  const pt = palavras.filter((p) => PALAVRAS_PT.has(p)).length;
  const en = palavras.filter((p) => PALAVRAS_EN.has(p)).length;
  if (pt === en) return idiomaPagina === "en" ? "en" : "pt";
  return pt > en ? "pt" : "en";
}
