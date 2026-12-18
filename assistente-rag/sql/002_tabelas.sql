-- 002 · Tabelas

-- Um documento é um arquivo Markdown da base de conhecimento.
create table public.documentos (
  id            text primary key,              -- ex.: 'pt/projeto-cdc'
  idioma        text not null check (idioma in ('pt', 'en')),
  fonte         text not null check (fonte in ('curriculo', 'site', 'rh', 'documento')),
  titulo        text not null,
  rotulo_fonte  text not null,                 -- o que aparece embaixo da resposta
  url           text,                          -- link opcional da fonte
  privado       boolean not null default false,-- true = veio da pasta fora do git
  hash          text not null,                 -- muda quando o conteúdo muda
  atualizado_em timestamptz not null default now()
);

-- Um trecho é um pedaço do documento, com o vetor que representa o sentido dele.
create table public.trechos (
  id            bigint generated always as identity primary key,
  documento_id  text not null references public.documentos(id) on delete cascade,
  ordem         int  not null,
  secao         text not null,
  texto         text not null,
  idioma        text not null check (idioma in ('pt', 'en')),
  embedding     extensions.vector(768) not null,
  -- Preenchida pelo próprio banco, sempre em dia com o texto.
  busca_texto   tsvector generated always as (
    case when idioma = 'pt'
      then to_tsvector('public.pt_sem_acento'::regconfig, secao || ' ' || texto)
      else to_tsvector('public.en_sem_acento'::regconfig, secao || ' ' || texto)
    end
  ) stored,
  unique (documento_id, ordem)
);
create index trechos_busca_texto_idx on public.trechos using gin (busca_texto);
-- Sem índice no vetor de propósito: com poucos trechos a busca exata é instantânea (decisão D22).

-- Quem se identificou no chat. Único lugar com dado pessoal de visitante.
create table public.contatos (
  id                    bigint generated always as identity primary key,
  email                 text not null unique check (email = lower(email)),
  nome                  text not null,
  empresa               text not null,
  cargo                 text not null,
  idioma                text not null check (idioma in ('pt', 'en')),
  consentimento_versao  text not null,
  consentimento_em      timestamptz not null default now(),
  bloqueado             boolean not null default false,  -- o Ryan pode bloquear alguém
  criado_em             timestamptz not null default now(),
  atualizado_em         timestamptz not null default now()
);

-- Uma sessão é um token entregue a um navegador. O banco guarda só o resumo (hash) do token.
create table public.sessoes (
  id          bigint generated always as identity primary key,
  contato_id  bigint not null references public.contatos(id) on delete cascade,
  token_hash  text not null unique,
  criado_em   timestamptz not null default now(),
  expira_em   timestamptz not null
);

-- Cada pergunta escrita, com o que o sistema fez com ela.
create table public.perguntas_log (
  id                bigint generated always as identity primary key,
  criado_em         timestamptz not null default now(),
  contato_id        bigint not null references public.contatos(id) on delete cascade,
  sessao_id         bigint references public.sessoes(id) on delete set null,
  idioma            text not null,
  pergunta          text not null,
  situacao          text not null check (situacao in (
                      'respondida', 'sem_informacao', 'sem_contexto', 'fora_do_escopo',
                      'bloqueada_tema', 'bloqueada_injecao', 'saudacao',
                      'saida_invalida', 'erro_llm', 'erro_interno')),
  resposta          text not null,
  fontes            jsonb not null default '[]',  -- [{"rotulo": "...", "url": "..."}]
  trechos           jsonb not null default '[]',  -- [{"id": 12, "similaridade": 0.81, "pos_vetor": 1, "pos_texto": 2}]
  similaridade_max  real,
  ms_total          int,
  ms_embedding      int,
  ms_busca          int,
  ms_llm            int,
  tokens_entrada    int,
  tokens_saida      int,
  modelo            text,
  versao_regras     text
);
create index perguntas_log_contato_idx on public.perguntas_log (contato_id, criado_em desc);

-- Contadores dos limites de uso. "janela" é o dia ('2026-11-10') ou o minuto ('2026-11-10T14:32').
create table public.limites_uso (
  chave     text not null,
  janela    text not null,
  contagem  int  not null default 0,
  primary key (chave, janela)
);
