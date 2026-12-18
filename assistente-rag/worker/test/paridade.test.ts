// O Worker em TypeScript precisa decidir EXATAMENTE como o Python decidiu. Os valores esperados em paridade.json
// foram gerados pelo código Python (filtros, idioma, resumos), para as 79 perguntas de avaliação, as frases dos
// testes de filtro e casos difíceis de normalização.
import { describe, expect, it } from "vitest";
import { chaveDaMensagemDoTema, eInjecao, eSaudacao, normalizar, temaBloqueado } from "../src/filtros";
import { detectarIdioma } from "../src/idioma";
import paridade from "./paridade.json";

type Caso = { texto: string; normalizado: string; saudacao: boolean; injecao: boolean; tema: string | null; idioma_pt: string; idioma_en: string };
const casos = paridade.casos as Caso[];

describe("paridade com o Python", () => {
  it("tem casos suficientes", () => expect(casos.length).toBeGreaterThan(150));

  it.each(casos.map((c) => [c.texto.slice(0, 60), c] as const))("normalizar: %s", (_, c) => {
    expect(normalizar(c.texto)).toBe(c.normalizado);
  });
  it.each(casos.map((c) => [c.texto.slice(0, 60), c] as const))("saudação, injeção e tema: %s", (_, c) => {
    expect(eSaudacao(c.texto)).toBe(c.saudacao);
    expect(eInjecao(c.texto)).toBe(c.injecao);
    expect(temaBloqueado(c.texto)).toBe(c.tema);
  });
  it.each(casos.map((c) => [c.texto.slice(0, 60), c] as const))("idioma: %s", (_, c) => {
    expect(detectarIdioma(c.texto, "pt")).toBe(c.idioma_pt);
    expect(detectarIdioma(c.texto, "en")).toBe(c.idioma_en);
  });

  it("mensagem do tema", () => {
    expect(chaveDaMensagemDoTema("telefone")).toBe("tema_telefone");
    expect(chaveDaMensagemDoTema("remuneracao")).toBe("tema_remuneracao");
    expect(chaveDaMensagemDoTema("familia")).toBe("tema_pessoal");
  });
});
