// Montagem da entrada enviada ao modelo. Porte de assistente/prompt.py. O texto das instruções fica em instrucoes.ts.
export { CANARIO, INSTRUCOES } from "./instrucoes";

export interface Trecho {
  documentoId: string;
  ordem: number;
  secao: string;
  texto: string;
  tituloDocumento: string;
}

/** Um trecho com o id curto (t1, t2...) que vale só dentro de um pedido. */
export interface TrechoNumerado {
  id: string;
  trecho: Trecho;
  rotulo: string; // ex.: "Formação — O Ryan já é formado?"
}

/** Tira < e > da pergunta, para o visitante não conseguir fechar a tag <pergunta>. */
export function limparPergunta(pergunta: string): string {
  return pergunta.replaceAll("<", " ").replaceAll(">", " ").trim();
}

/** Dá a cada trecho um id t1, t2... e monta o rótulo "fonte — seção". */
export function numerar(trechos: Trecho[], rotulosFonte: Record<string, string>): TrechoNumerado[] {
  return trechos.map((t, i) => ({
    id: `t${i + 1}`,
    trecho: t,
    rotulo: `${rotulosFonte[t.documentoId] ?? t.tituloDocumento} — ${t.secao}`,
  }));
}

/** O texto enviado ao modelo: os trechos em <contexto> e a pergunta em <pergunta>. */
export function montarEntrada(trechos: TrechoNumerado[], pergunta: string): string {
  const partes = ["<contexto>"];
  for (const t of trechos) {
    const rotulo = t.rotulo.replaceAll('"', "'");
    partes.push(`<trecho id="${t.id}" fonte="${rotulo}">\n${t.trecho.texto}\n</trecho>`);
  }
  partes.push("</contexto>", "", `<pergunta>\n${limparPergunta(pergunta)}\n</pergunta>`);
  return partes.join("\n");
}
