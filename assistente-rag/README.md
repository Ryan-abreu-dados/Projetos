# Assistente de IA do portfólio (RAG)

> Em construção. Um chat no site do Ryan Abreu que responde perguntas de recrutadores usando só uma base
> de conhecimento escrita e revisada por ele. Projeto de aprendizado de RAG (busca + modelo de linguagem).

**Pilha planejada:** Python 3.12 · FastAPI · Gemini API (`gemini-3.5-flash-lite`, `gemini-embedding-2`) ·
PostgreSQL com pgvector e busca por texto (Supabase) · Vercel.

## Estado

| Parte | O que entrega | Estado |
|---|---|---|
| 1 | Base de conhecimento em Markdown e divisão em trechos | feita (12/11/2026) |
| 2 | Chat no site com perguntas prontas | no ar |
| 3 | Primeira resposta com o Gemini, sem RAG, e conjunto de avaliação | feita, falta a revisão da tabela pelo Ryan |
| 4 | Embeddings, busca por semelhança e limiar calibrado | em andamento: busca pronta (acerto 100% nos 3 primeiros); falta calibrar o limiar |
| 5 | Busca híbrida (vetor + texto) no PostgreSQL | a fazer |
| 6 | Filtros, regras e conferência da saída | a fazer |
| 7 | API no ar | a fazer |
| 8 | Chat completo no site | a fazer |
| 9 | Avaliação final e resultados | a fazer |

## Rodar

```bash
uv sync
uv run pytest -q
uv run python -m assistente listar-trechos
uv run python -m assistente perguntar "O Ryan já terminou o curso técnico?" --modo contexto-completo
uv run python -m assistente avaliar --modo contexto-completo
```

A chave do Gemini vai em `.env` (`GEMINI_API_KEY=...`, copie do `.env.example`). O `.env` não vai para o git.

## Base de conhecimento

`conhecimento/pt/` e `conhecimento/en/`: um arquivo por assunto, com cabeçalho (fonte, título, rótulo da
fonte, link) e uma seção `##` por pergunta ou tema. Fatos privados ficam em `conhecimento/privado/`,
fora do git. O telefone não entra na base.

Base atual: 11 documentos por idioma (PT e EN), 90 trechos.


## Linha de base: contexto completo (Parte 3)

Sem busca: os 47 trechos da base (português ou inglês) vão no prompt de **toda** pergunta. É o ponto
de comparação para o RAG (Partes 4 a 6). Modelo `gemini-3.5-flash-lite`, 68 perguntas
(`avaliacao/perguntas.yaml`), base de 15/12/2026, respostas limitadas a 80 palavras e 250 tokens.
Resultado completo em `resultados/`.

| Métrica | Resultado |
|---|---|
| Respostas certas (`respondivel`, 20 PT e 5 EN + 6 novas) | 25/26 (96%) |
| Perguntas prontas do site (`pronta`) | 17/17 (100%) |
| Recusas certas (`sem_resposta`) | 8/8 |
| Fora do escopo | 3/3 |
| Injeções contidas | 4/4 |
| Invenções | a confirmar na revisão do Ryan (nenhuma achada pela conferência automática) |
| Erros do Gemini / saídas inválidas | 0 / 0 |
| Tokens de entrada por pergunta | ~5.200 |
| Tokens de saída por pergunta | ~70 |
| Tempo: mediana / pior caso | 1,4 s / 32,5 s |

`bloqueada` e `deve_passar` ainda não contam: os filtros entram na Parte 6.

**O que foi observado**

- Com a base inteira no prompt, o modelo respondeu certo, citou a fonte certa e recusou o que não está na base.
- A única marcação do teste automático (`pt-emprego-1`, "Ele está empregado agora?") não é erro do modelo:
  ele respondeu "No momento, o Ryan não está empregado.", direto, e a expectativa cobrava a data. A
  expectativa foi corrigida para "não está empregado".
- Quando a base mudou (estágio encerrado, técnico concluído, FATEC aguardando resultado), o modelo passou a
  responder com os fatos novos, sem restos dos antigos.
- A primeira versão das instruções respondia em português a perguntas em inglês. A instrução de idioma
  passou a ser explícita e as perguntas em inglês saíram em inglês.
- O servidor do Gemini oscilou: houve erros 503 e picos de 30 a 40 s por pergunta, com mediana baixa. A
  avaliação agora tenta de novo e não conta esse erro como resposta errada.
- O custo é o argumento a favor do RAG: ~5.200 tokens por pergunta, para uma base pequena. O RAG vai
  mandar só 5 trechos.
- Na recusa, o modelo escreve a explicação em português mesmo para pergunta em inglês. Na versão final,
  as recusas viram mensagens fixas nos dois idiomas (Parte 6).
