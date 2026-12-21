import { describe, expect, it } from "vitest";
import { semAcentos } from "../src/fluxo";

describe("resposta sem acentos", () => {
  it("detecta português sem acento", () => {
    expect(semAcentos("O WorkKit e um site gratuito e sem cadastro criado pelo Ryan nas areas administrativa e financeira.")).toBe(true);
    expect(semAcentos("O Ryan nao tem formacao em Ciencia da Computacao, mas concluiu o tecnico em Sistemas.")).toBe(true);
  });
  it("não reprova texto acentuado, curto ou sem palavras suspeitas", () => {
    expect(semAcentos("O WorkKit é um site gratuito e sem cadastro criado pelo Ryan nas áreas administrativa e financeira.")).toBe(false);
    expect(semAcentos("Sim.")).toBe(false);
    expect(semAcentos("The Ryan uses PostgreSQL, Python and Supabase in his projects at work every single day.")).toBe(false);
  });
});
