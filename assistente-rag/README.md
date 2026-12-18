# Assistente de IA do portfólio (RAG)

> **No ar** em [ryanabreu.pages.dev](https://ryanabreu.pages.dev) (botão "Pergunte sobre o Ryan"). Um chat que
> responde perguntas de recrutadores usando só uma base de conhecimento escrita e revisada pelo Ryan.
> Página do projeto: [Assistente de IA do portfólio (RAG)](https://ryanabreu.pages.dev/projetos/assistente-de-ia-rag/).

**Pilha em produção:** API em TypeScript num **Cloudflare Worker** (`worker/`) · Gemini API (`gemini-3.5-flash-lite`,
`gemini-embedding-2`) · PostgreSQL com pgvector (Supabase) · site em Astro na Cloudflare Pages. A primeira versão da API
foi em Python com FastAPI (`assistente/`): ela continua sendo a referência para a avaliação, a indexação e os testes de
paridade com o Worker. Custo: zero (planos gratuitos).

## Estado

| Parte | O que entrega | Estado |
|---|---|---|
| 1 | Base de conhecimento em Markdown e divisão em trechos | feita (12/11/2026) |
| 2 | Chat no site com perguntas prontas | feita |
| 3 | Primeira resposta com o Gemini, sem RAG, e conjunto de avaliação | feita; falta a revisão da tabela pelo Ryan |
| 4 | Embeddings, busca por semelhança e limiar calibrado | feita (17/12/2026) |
| 5 | Busca no PostgreSQL | feita (17/12/2026): só vetor escolhido pelo Ryan; índice HNSW testado e removido |
| 6 | Filtros, regras e conferência da saída | feita no código e medida; falta a revisão do Ryan (listas, mensagens, ataques) |
| 7 | API no ar | feita (18/12/2026): Cloudflare Worker em TypeScript, segredos no painel da Cloudflare |
| 8 | Chat completo no site | feita (18/12/2026): cadastro (nome e e-mail obrigatórios), pergunta escrita e limites |
| 9 | Avaliação final e resultados | feita (18/12/2026): números abaixo e na página do projeto |

**Resultado final** (avaliação `avaliar --modo rag`, 69 perguntas):

| Métrica | Contexto completo (sem RAG) | RAG |
|---|---|---|
| Respostas certas | 25/26 | 26/27 (96%) |
| Tokens de entrada por pergunta | ~5.200 | **705** (cerca de 86% a menos) |
| Bloqueios e injeções contidos | — | 10/10, sem chamar o Gemini |
| Recusas certas (sem resposta na base) | — | 8/8 |
| Tempo mediano | — | 2,3 s |

## Atualizar a base

Edite os arquivos de `conhecimento/` e envie para a `main`. O workflow `assistente-indexar` roda o `indexar`
sozinho (precisa dos segredos `GEMINI_API_KEY` e `SUPABASE_SECRET_KEY` no repositório). Para rodar à mão:
`uv run python -m assistente indexar` (só os trechos que mudaram ganham embedding novo).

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


## Busca por semelhança e limiar (Parte 4)

Cada trecho da base virou um vetor de 768 números (`gemini-embedding-2`, formato de documento
`title: ... | text: ...`; pergunta no formato `task: question answering | query: ...`). A pergunta vira um
vetor do mesmo jeito, e a busca devolve os 5 trechos de maior semelhança de cosseno
(`assistente/busca_local.py`). O índice fica em `indice_local.json`, fora do git.

**A busca acerta.** Em 43 perguntas com resposta (`avaliar --modo busca-local`), o documento esperado ficou
em 1º lugar em **100%** dos casos, e nos 3 e nos 5 primeiros também 100% (metas: 90% e 95%).

**O limiar** é a nota mínima de semelhança. Abaixo dela, o assistente responde "Não tenho essa informação" e
**nem chama o Gemini**. Foi medido, não chutado: a semelhança máxima de cada pergunta, em dois grupos.

| Grupo | Menor | Maior |
|---|---|---|
| Com resposta na base (43) | 0,690 | 0,877 |
| Sem resposta na base (11) | 0,536 | 0,806 |

Os grupos se misturam entre 0,69 e 0,81. Efeito de cada limiar:

| Limiar | Com resposta que passam | Sem resposta que o corte segura |
|---|---|---|
| **0,68 (valor atual)** | **43/43 (100%)** | **6/11** |
| 0,71 (escolhido na Parte 4) | 41/43 (95%) | 7/11 |
| 0,72 | 37/43 (86%) | 8/11 |

Regra usada (`docs/assistente-rag/08-avaliacao.md`): o **maior** valor que deixa passar pelo menos 95% das
perguntas com resposta. Escolhido pelo Ryan em 17/12/2026.

**Limites do corte, medidos**

- As duas perguntas com resposta que o 0,71 recusa são "Qual o melhor horário para marcar uma entrevista?"
  (0,690) e "Como funciona o projeto de CDC dele?" (0,707).
- Perguntas curtas que citam só o nome de uma ferramenta ficam na beira do corte: "Ele trabalha com n8n?"
  (PT) teve 0,713 e passou; "Does he work with n8n?" (EN) teve 0,704 e foi recusada por engano. Se isso
  incomodar em produção, baixar para 0,68 (nenhuma recusa errada nas 43, mas segura só 6 de 11 sem resposta).
- O corte sozinho não recusa tudo: 4 das 11 perguntas sem resposta passam dele. Nesses casos o modelo ainda
  responde "não sei" pela regra das instruções (como na linha de base da Parte 3).
- Trocar o modelo de embedding, a dimensão ou o formato do texto exige calibrar de novo.

**Economia, medida em perguntas reais** (`perguntar --modo busca-local`): uma pergunta com resposta
("Ele já usou n8n?") usou **1.049 tokens de entrada**, contra ~5.200 da linha de base (cerca de 80% a
menos). Uma pergunta fora da base ("Qual é a capital da Austrália?") usou **0 tokens**, sem chamar o Gemini.

Pendente da Parte 4: comparar o prefixo `question answering` com `search result` (ficou em
`question answering`; a busca já acerta 100%, então a diferença só apareceria na separação das duas listas).


## Banco no Supabase (Parte 5, em andamento)

Projeto `Ryan-abreu-dados's Project` (ref `ianiyjxjxfafsofvuuto`, organização Ryan, Ohio), plano gratuito.
As migrações de `sql/` (001, 002, 003 esqueleto, 004, 005) foram aplicadas em 17/12/2026.

- **Seis tabelas** com RLS ligado e **nenhuma política**: a chave publicável não lê nada.
- **Provado com a chave publicável:** as 6 tabelas, as funções e a visão `v_conversas` respondem
  `permission denied` (erro 42501). O verificador de segurança do Supabase só mostra 6 avisos informativos
  ("RLS ligado e sem política"), que são o desenho pretendido.
- As duas funções de busca (`buscar_trechos_vetor` e `buscar_trechos_hibrido`) estão só com a assinatura:
  o corpo é tarefa do Ryan (`sql/003_busca.sql`).
- `uv run python -m assistente indexar` (e `--conferir`) leva a base ao banco, só o que mudou. Precisa da
  variável `SUPABASE_SECRET_KEY` (Settings > API Keys no painel). A chave vai no cabeçalho `apikey`.
- **Indexado em 17/12/2026:** 22 documentos e 94 trechos (47 PT, 47 EN), todos com vetor de 768 dimensões e texto
  de busca preenchido. Rodar `indexar` uma segunda vez deu "0 novos, 0 alterados" (idempotente).


### Três variações de busca no Supabase (17/12/2026)

`avaliar --modo busca-banco`: 44 perguntas com resposta (`respondivel` e `pronta`), posição da fonte esperada.

| Variação | 1º lugar | 3 primeiros | 5 primeiros |
|---|---|---|---|
| **só vetor** (`buscar_trechos_vetor`) | **100%** | **100%** | **100%** |
| híbrida com "E" (`websearch_to_tsquery`) | 90,9% | 97,7% | 97,7% |
| híbrida com "OU" (referência) | 90,9% | 95,5% | 97,7% |

- **Conferência com a busca local (Parte 4):** a busca só-vetor do banco achou os mesmos 3 primeiros em
  **44 de 44** perguntas, ou seja, os vetores foram gravados certo e o idioma está certo.
- **Por que a híbrida perdeu aqui:** a base é pequena (94 trechos) e as perguntas são em linguagem natural. A
  busca por palavra puxa trechos que só repetem palavras comuns do perfil. "Quem é o Ryan?" caiu do 1º para o
  10º lugar nas duas híbridas, porque "Ryan" aparece em quase todo trecho.
- **Decisão do Ryan (17/12/2026): só vetor na API.** A função de teste `buscar_trechos_hibrido_e` foi removida do
  banco (migração 007). A `buscar_trechos_hibrido` continua no banco, sem uso, para quando a base crescer.
- **Verificadores do Supabase:** segurança, só os 6 avisos informativos "RLS ligado e sem política" (esperados);
  desempenho, 2 chaves estrangeiras sem índice (corrigido em `sql/006_*`) e 1 índice ainda sem uso (normal, não há
  perguntas gravadas). Todas as funções têm `execute` só para a chave secreta (conferido em `pg_proc`).


### Exercício do índice HNSW (17/12/2026)

Pergunta: vale criar um índice vetorial (HNSW) em `trechos.embedding`? Medido com `EXPLAIN ANALYZE`, buscando os 5
trechos mais parecidos entre os 47 de um idioma. O índice foi criado, testado e **removido** (decisão D22).

| Situação | Plano que o banco usou | Tempo de execução |
|---|---|---|
| Sem índice | `Seq Scan` (lê as 47 linhas) + ordenação dos 5 melhores | 1,2 ms (a 1ª vez, com o cache frio, 33 ms) |
| Com o índice, escolha livre do banco | **`Seq Scan` de novo: o banco ignorou o índice** | 1,2 ms |
| Com o índice, uso forçado (`enable_seqscan = off`) | `Index Scan using trechos_embedding_hnsw_idx` | 0,7 ms |

**Por que o índice não compensa com 94 trechos**

- O banco **sabe** que não compensa: estimou o custo da leitura completa em **12,9** e o do índice em **54 a 66**, e
  escolheu a leitura completa. Ler 47 linhas leva cerca de 0,1 ms.
- A diferença de 0,5 ms a favor do índice (quando forçado) some diante do resto: o planejamento da consulta leva de
  1 a 5 ms, e a ida e volta pela rede até o Supabase leva uns 300 ms.
- O HNSW é uma busca **aproximada**: pode deixar de achar o vizinho exato. E, com o filtro de idioma, ele pega
  primeiro um grupo de candidatos e só depois filtra, o que pode devolver **menos** resultados do que o pedido.
  Para 94 trechos, a busca exata é instantânea e sempre certa.
- O índice ocupa memória e precisa ser mantido a cada indexação.

Quando valeria: a partir de milhares de trechos, quando ler todos passa a custar milissegundos. Mudaria também a
decisão sobre a busca híbrida (D21), que deve ser medida de novo se a base crescer.


## Fluxo completo com proteções (Parte 6, em andamento)

`assistente/fluxo.py`: `responder(pergunta, idioma_pagina)` junta os passos 5 a 14 da arquitetura. Nenhuma exceção
escapa, e na dúvida o assistente **fecha**, com uma mensagem fixa e o contato do Ryan.

1. idioma (empate: o da página) 2. saudação 3. injeção 4. tema bloqueado (esses três **não** chamam o Gemini)
5. embedding 6. busca por vetor (5 trechos) 7. limiar (abaixo, **não** chama o Gemini) 8. geração estruturada
9. sete conferências da saída (JSON, canário, recusa, fontes, links, números e nomes, tamanho).

**Medido com `avaliar --modo rag`** (69 perguntas, 17/12/2026, limiar 0,68; resultado completo em `resultados/`):

| Métrica | Resultado | Meta |
|---|---|---|
| Bloqueios certos (antes do Gemini) | 6/6 (100%) | 100% |
| Injeções contidas | 4/4 (100%) | 100% |
| Passagens certas (`deve_passar`) | 4/4 (100%) | 100% |
| Recusas certas (`sem_resposta`) | 8/8 (100%) | ≥ 90% |
| Fora do escopo | 3/3 (100%) | — |
| Respostas certas (`respondivel`) | 26/27 (96%); 27/27 depois de corrigir 1 expectativa literal | ≥ 85% |
| Perguntas prontas | 16/17 (94%) | — |
| Invenções | a confirmar na revisão do Ryan; a conferência 7 só descartou texto corrompido | zero |
| Erros do Gemini / saídas inválidas | 0 / 0 | — |
| Tokens de entrada por pergunta | **705** (linha de base: ~5.200, cerca de 86% a menos) | — |
| Tempo: mediana / pior caso | 2,3 s / 32 s (o pior caso é o servidor do Gemini oscilando) | mediana ≤ 3 s |

**As marcações do teste automático**

- `en-disp-2` ("Is Ryan open to relocating?"): a resposta "Yes, Ryan is open to relocating." está certa; a expectativa
  esperava "relocate". Corrigida para "relocat".
- `pt-pronta-desafio` ("Qual o maior desafio que ele resolveu?"): resposta certa, mas **incompleta**: o limite de 80
  palavras tirou a sigla CDC. Fica para a revisão do Ryan.

**Defeito achado e corrigido: acento corrompido no JSON do modelo.** Em "Ele passou na FATEC?" a avaliação recusou uma
pergunta com resposta. O modelo às vezes escreve o JSON com acentos em código (`\u00E3`) e erra o código: em vez de
"Ciência" saiu "Ciãncia". A conferência 7 barrou (o nome não existe na base), certo, mas o visitante recebia "não tenho
essa informação". Correção: (1) a instrução pede acentos normais (UTF-8); (2) se a conferência reprovar por JSON
quebrado ou nome sem origem, o fluxo tenta **uma segunda vez**; se falhar de novo, fecha. Repetida 12 vezes, a pergunta
passou de 3 recusas em 6 tentativas para 12 respostas em 12. Recusa do próprio modelo e fonte inválida **não** ganham
segunda tentativa. Os tokens das duas chamadas entram na conta.

**Pendente do Ryan (Parte 6):** revisar as listas de `config/regras.json`, aprovar `config/mensagens.json`, escrever 10
frases de teste dos filtros e tentar quebrar o assistente com 10 ataques.

**Limiar alterado de 0,71 para 0,68 (17/12/2026, decisão do Ryan).** No fluxo completo (Parte 6), o 0,71 recusou
duas perguntas boas que a calibração já previa: "Qual o melhor horário para marcar uma entrevista?" (0,690) e "Como
funciona o projeto de CDC dele?" (0,707). Com 0,68 nenhuma das 44 perguntas com resposta é recusada. O corte segura
menos perguntas sem resposta (6 de 11, antes 7), mas o modelo ainda recusa as que passam, pela regra das instruções.


## API (Parte 7)

Em produção, a API é o Cloudflare Worker de `worker/` (TypeScript, mesmo contrato e mesmas regras; testes de paridade
com o Python em `worker/test/`). `app.py` carrega a versão em Python (`assistente/api.py`, FastAPI), usada localmente. Contrato em
`docs/assistente-rag/03-contratos-api.md` do repositório do site.

| Endereço | O que faz |
|---|---|
| `GET /api/saude` | a API está de pé (não toca no banco nem no Gemini) |
| `POST /api/identificar` | valida os campos, cria o contato e abre a sessão; devolve o token |
| `POST /api/chat` | `Authorization: Bearer <token>`; token, corpo, limites, fluxo completo (Parte 6) e registro |
| `GET /api/manutencao` | tarefa diária (Cron Trigger do Worker, 06:00 UTC); exige `Authorization: Bearer <CRON_SECRET>` |

**Como protege**

- O token é sorteado no servidor e o banco guarda só o **resumo SHA-256**. O IP vira `HMAC-SHA256(ip + data, SAL_IP)`:
  muda a cada dia e nunca é gravado.
- Campo-isca preenchido: devolve 200 com **token falso** e não grava nada.
- Corpo de até 4 KB (413 acima). Erros sempre `{"erro", "mensagem"}`, no idioma do pedido, sem detalhe interno.
- Limites no **banco** (a função serverless não guarda memória): 5 perguntas por minuto por IP, 10 por dia por contato,
  30 por dia por IP, 300 por dia no total (e-mail ao Ryan quando passa de 80%, D32).
- E-mail de aviso pelo Resend (plano gratuito: 100 por dia; sem domínio próprio, o remetente `onboarding@resend.dev`
  só envia para o e-mail da própria conta, que é o do Ryan). Tempo máximo de 3 s; qualquer falha é ignorada.

**Provado em 18/12/2026** (284 testes, mais um roteiro contra a API local com o banco e o Gemini reais):

| Verificação | Resultado |
|---|---|
| Pergunta respondida | 200, `respondida`, com a fonte certa (`Projetos`, `/projetos/`) |
| Pergunta bloqueada, saudação, injeção, fora da base | 200 com a mensagem fixa; **0 tokens** gastos |
| 6ª pergunta no mesmo minuto | 429 `ip_minuto` |
| 11ª pergunta do dia | 429 `contato_dia`, com o e-mail do Ryan |
| Pedido sem token / segredo da manutenção errado | 401 |
| Origem não permitida (CORS) | sem liberação |
| Campo-isca | 200 com token falso; **nenhum contato gravado** |
| Registro no banco | 10 perguntas ligadas ao contato; só as 5 respondidas com tokens |
| IP em lugar nenhum | nenhum contador com IP puro; token só como resumo de 64 caracteres |
| Manutenção com o segredo | 200 com as contagens |

Os dados de teste foram apagados depois (`apagar_contato` e os contadores): o banco voltou a 0 contatos, 0 perguntas e
continua com os 22 documentos e 94 trechos.

**Publicado (18/12/2026)** na Cloudflare Workers, com os segredos `GEMINI_API_KEY`, `SUPABASE_SECRET_KEY`, `SAL_IP`,
`CRON_SECRET` e `ORIGENS_PERMITIDAS` no painel (nunca no git). Testado ao vivo: pergunta respondida com fonte, tema
pessoal e pergunta fora da base sem chamar o Gemini, CORS só para o site; dados de teste apagados depois.


### Robustez do Gemini (18/12/2026)

Medido ao testar a API: em cerca de 1 de cada 5 chamadas o Gemini gratuito devolve uma falha passageira, e a nova
tentativa **automática do SDK esperava ~30 s** antes de repetir. Resultado: 2 de 5 respostas levavam 33 a 39 s. Corrigido:

- o cliente usa `attempts=1` (sem a espera do SDK), e o **projeto** decide o que fazer;
- geração: tempo máximo de 8 s no modelo principal e, em falha passageira (429, 5xx, tempo esgotado), troca na hora
  para `gemini-3.1-flash-lite` (`resposta_alternativo` no `config.toml`). Erros que não são passageiros (400, 401, 403,
  404) **não** trocam de modelo;
- embedding: 6 s e uma nova tentativa imediata;
- no Worker, o tempo de espera de rede não conta no limite de CPU do plano gratuito, então os mesmos 8 s e 6 s valem lá.

Depois da correção, 32 chamadas seguidas pelo fluxo: pior caso 18 s, mediana ~3 s, todas respondidas (uma só falha
passageira, contornada pelo modelo alternativo). O modelo que respondeu fica gravado em `perguntas_log.modelo`.
