---
fonte: site
titulo: Projetos do Ryan
rotulo_fonte: Projetos
url: /projetos/
atualizado: 2026-12-18
---

## Quais projetos o Ryan já fez?
O projeto público do Ryan é a replicação incremental com CDC no PostgreSQL, que está no GitHub. Ele
também criou o organizador de arquivos em Python na Tel Contact Center, o próprio site de portfólio e
este assistente de IA (RAG), que já está no ar. No trabalho, sem números internos, ele fez a
replicação CDC entre os bancos da empresa, criou com o gestor o pipeline de cobrança automatizada, que está em produção, e montou uma
visão de contatos desqualificados para o time comercial.

## Replicação incremental com CDC no PostgreSQL (projeto público)
O Ryan ligou a replicação lógica nativa do PostgreSQL entre o banco de uma loja virtual e um banco
analítico, com dados sintéticos gerados com Faker: 370.708 linhas na carga inicial, em 4 tabelas, e cerca
de 85 operações por segundo na simulação. Cada INSERT, UPDATE e DELETE confirmado na origem sai do log de
transações (WAL) e é aplicado no destino. O projeto é sobre o que acontece quando algo sai do lugar.

## Resultados medidos no projeto de CDC
Com o destino desligado por 30 segundos, o WAL retido na origem subiu de 1,77 para 3,39 MB; religado, o
destino alcançou a origem em 0,72 segundo. Uma conexão de replicação derrubada voltou sozinha em 2,47
segundos. O atraso medido da origem ao destino teve mediana de 0,3 ms e p99 de 3,3 ms, com os dois bancos
na mesma máquina.

## Reconciliação por md5 no projeto de CDC
A replicação lógica não acusa uma linha alterada direto no destino: continua sem erro e o dado fica
errado. Por isso o Ryan criou uma reconciliação que compara os dois lados por faixas de 10 mil ids, com
contagem e md5, e só desce linha a linha nas faixas diferentes. No teste, ele alterou 3 linhas no
destino; a replicação não acusou nada, e a reconciliação achou as 3 e copiou de volta o valor da origem.
O projeto tem 11 testes cobrindo as falhas e roda com Docker e GitHub Actions.

## O que o Ryan aprendeu com o projeto de CDC
WAL retido é o custo de um destino parado e, sem limite, enche o disco da origem. No destino, chave
estrangeira não protege nada que venha da replicação. E replicação "verde" não quer dizer dado certo:
conferir o conteúdo é outro trabalho.

## Assistente de IA do site (projeto RAG, no ar)
O Ryan construiu um chat para o próprio site que responde perguntas de recrutadores usando só uma base de conhecimento escrita e revisada por ele. É um projeto de RAG: o sistema busca os trechos certos da base e entrega só eles ao modelo de linguagem, que responde com base neles. A pilha é TypeScript num Cloudflare Worker (a primeira versão foi em Python com FastAPI), Gemini API, PostgreSQL com pgvector (Supabase) e o site em Astro na Cloudflare. Tem limites de uso, conferência das respostas e avaliação por perguntas de teste. O código fica no GitHub, no repositório Projetos.

## Pipeline de cobrança automatizada (projeto do estágio)
O escritório atua em processos como auxílio-doença e auxílio-acidente; quando o cliente ganha, paga os honorários, mas parte dos clientes atrasava. Junto com o gestor, o Ryan criou um sistema que integra a API do Conta Azul (o sistema financeiro) com o banco de dados do escritório para saber quem deve e desde quando. O sistema manda lembrete pelo WhatsApp na data do pagamento e depois só para os atrasados, com limite de envios por dia. Se o cliente responde, a conversa vai para a pessoa responsável pela cobrança; se manda o comprovante, ele fica salvo para o financeiro dar baixa no Conta Azul. Há um painel para a gestora (quanto foi recuperado e quanto falta), uma tela para editar a mensagem e escolher quem recebe e uma tela para a equipe de cobrança ver quem recebe mensagem no dia. O sistema ficou em produção, recuperando valores em atraso e reduzindo a inadimplência. Os números e os clientes são internos da empresa e não são divulgados. A página do projeto está no site, em Projetos.
