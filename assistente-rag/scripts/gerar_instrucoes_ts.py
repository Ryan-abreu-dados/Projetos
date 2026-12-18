"""Gera worker/src/instrucoes.ts a partir de assistente/prompt.py, para o Worker (TypeScript) usar o MESMO texto."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from assistente.prompt import CANARIO, INSTRUCOES

esc = INSTRUCOES.replace("\\", "\\\\").replace("`", "\\`").replace("${", "\\${")
Path("worker/src/instrucoes.ts").write_text(
    "// GERADO a partir de assistente/prompt.py (INSTRUCOES). Para mudar o texto, mude lá e rode:  uv run python scripts/gerar_instrucoes_ts.py\n"
    "// Um teste confere que este arquivo é idêntico ao do Python.\n"
    f'export const CANARIO = "{CANARIO}";\n\nexport const INSTRUCOES = `{esc}`;\n',
    encoding="utf-8",
)
print("worker/src/instrucoes.ts gerado")
