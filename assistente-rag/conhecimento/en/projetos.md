---
fonte: site
titulo: Ryan's projects
rotulo_fonte: Projects
url: /en/projects/
atualizado: 2026-12-18
---

## What projects has Ryan built?
Ryan's public project is incremental replication with CDC in PostgreSQL, available on GitHub. He also
built the Python file organizer at Tel Contact Center, his own portfolio site and this AI assistant
(RAG), which is now live. At work, without internal numbers, he built the CDC replication between the
company's databases, built the automated billing pipeline with his manager, which is in production, and built a view of disqualified leads for
the sales team.

## Incremental replication with CDC in PostgreSQL (public project)
Ryan set up native PostgreSQL logical replication between an online store database and an analytical
database, with synthetic data generated with Faker: 370,708 rows in the initial load, across 4 tables,
and about 85 operations per second in the simulation. Every INSERT, UPDATE and DELETE committed at the
source leaves the transaction log (WAL) and is applied at the target. The project is about what happens
when something goes wrong.

## Results measured in the CDC project
With the target stopped for 30 seconds, the WAL retained at the source grew from 1.77 to 3.39 MB; once
restarted, the target caught up with the source in 0.72 seconds. A dropped replication connection came
back on its own in 2.47 seconds. The measured lag from source to target had a median of 0.3 ms and a p99
of 3.3 ms, with both databases on the same machine.

## md5 reconciliation in the CDC project
Logical replication does not flag a row changed directly at the target: it keeps running without errors
and the data stays wrong. That is why Ryan built a reconciliation that compares both sides in ranges of
10,000 ids, with counts and md5, and only goes row by row in the ranges that differ. In the test, he
changed 3 rows at the target; the replication flagged nothing, and the reconciliation found all 3 and
copied the source value back. The project has 11 tests covering the failures and runs with Docker and
GitHub Actions.

## What Ryan learned from the CDC project
Retained WAL is the cost of a stopped target and, with no limit, it fills the source's disk. At the
target, foreign keys protect nothing that comes from replication. And "green" replication does not mean
correct data: checking the content is a separate job.

## AI assistant for the site (RAG project, live)
Ryan built a chat for his own site that answers recruiters' questions using only a knowledge base written and reviewed by him. It is a RAG project: the system finds the right pieces of the base and hands only those to the language model, which answers based on them. The stack is TypeScript on a Cloudflare Worker (the first version was Python with FastAPI), the Gemini API, PostgreSQL with pgvector (Supabase) and the Astro site on Cloudflare. It has usage limits, answer checks and an evaluation made of test questions. The code is on GitHub, in the Projetos repository.

## Automated billing pipeline (internship project)
The law firm handles cases such as sickness and accident benefits; when clients win, they pay the firm's fees, but some clients paid late. Together with his manager, Ryan built a system that integrates the Conta Azul API (the financial system) with the firm's database to know who owes and since when. The system sends a WhatsApp reminder on the due date and after that only to overdue clients, with a daily sending limit. If the client replies, the conversation goes to the person in charge of billing; if they send a receipt, it is saved so the finance team can settle it in Conta Azul. There is a dashboard for the manager (how much was recovered and how much is still open), a screen to edit the message and choose who receives it, and a screen for the billing team to see who gets a message that day. The system went into production, recovering overdue payments and reducing delinquency. The numbers and the clients are internal to the company and are not disclosed. The project page is on the site, under Projects.

## Prova Real (Claude Code plugin)
Prova Real is an open source Claude Code plugin by Ryan, under the MIT license, that validates startup ideas. The `validar` skill interviews the person with about 10 questions, one at a time, and scores six areas from 0 to 3 (pain, current alternative, payment, first 100 customers, retention and execution), only from proof. The result is a verdict: STOP, VALIDATE FIRST or BUILD THE MINIMUM. The `plano` skill finds the riskiest assumption and gives a cheap, no-code experiment to run in 7 days. The project has automatic tests and the code is on GitHub, in the prova-real repository. The project page is on the site, under Projects.

## How to install Prova Real
In Claude Code, Prova Real is installed with two commands: `/plugin marketplace add Ryan-abreu-dados/prova-real` and then `/plugin install prova-real@prova-real`. To use it, the command is `/prova-real:validar` followed by the idea, and `/prova-real:plano` for the action plan. You can also use it without installing anything: copy the PROMPT.md file from the repository and paste it into Claude, ChatGPT or another AI.

## WorkKit (free tools site)
WorkKit is a free site, with no sign-up, built by Ryan, that gathers 17 everyday tools in three areas: Administrative (text converter, word counter, Word to PDF and others), Financial (percentage, discount, installment, compound interest and ROI calculators) and HR / Personal (unit converter, hours calculator, password generator, Pomodoro timer and QR code generator). It started because, for each simple task, people search and jump between several sites; Ryan wanted to put everything on one site. It is built with React, TypeScript, Vite, Tailwind CSS and Supabase, and the tools run in the browser, sending no text or file to any server. The address is workkit.com.br and the project page is on this site, under Projects.

## Santander challenge (ledger, Kafka and idempotency)
At a Santander tech meetup, Ryan saw a case about keeping an investment account's balance right even with failures, delays and duplicate events. Besides the architecture diagram asked for, he built an MVP with Python, Kafka and MySQL in Docker, with 16 end-to-end tests. The solution uses an immutable ledger (no UPDATE ever, only reversals), idempotency by event id and reserving the money before the purchase. The platform, the back-office and the B3 are simulated, and the data is fictional. He told the story in an article and a video, and the code is on GitHub, in the Desafio-Santander- repository.
