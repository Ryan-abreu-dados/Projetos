// Confere que config.ts diz o mesmo que config/config.toml (a fonte do lado Python) e que as regras compilam.
import { readFileSync } from "node:fs";
import { parse } from "smol-toml";
import { describe, expect, it } from "vitest";
import { CONFIG } from "../src/config";
import { INSTRUCOES } from "../src/instrucoes";

const toml = parse(readFileSync(new URL("../../config/config.toml", import.meta.url), "utf8")) as any;

describe("config.ts x config.toml", () => {
  it("busca e limites", () => {
    expect(CONFIG.busca.limiarSimilaridade).toBe(toml.busca.limiar_similaridade);
    expect(CONFIG.busca.trechos).toBe(toml.busca.trechos);
    expect(CONFIG.limites.contatoDia).toBe(toml.limites.contato_dia);
    expect(CONFIG.limites.ipMinuto).toBe(toml.limites.ip_minuto);
    expect(CONFIG.limites.globalDia).toBe(toml.limites.global_dia);
    expect(CONFIG.limites.respostaMax).toBe(toml.limites.resposta_max);
  });
  it("modelos", () => {
    expect(CONFIG.modelos.resposta).toBe(toml.modelos.resposta);
    expect(CONFIG.modelos.respostaReserva).toBe(toml.modelos.resposta_reserva);
    expect(CONFIG.modelos.embedding).toBe(toml.modelos.embedding);
    expect(CONFIG.modelos.dimensoes).toBe(toml.modelos.dimensoes);
  });
  it("instruções trazem o canário e a regra dos acentos literal", () => {
    expect(INSTRUCOES).toContain("RA-K4V9-CANARIO");
    expect(INSTRUCOES).toContain("\\u00E3");
  });
});
