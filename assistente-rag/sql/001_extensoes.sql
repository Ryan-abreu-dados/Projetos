-- 001 · Extensões e configuração da busca por texto
-- No Supabase, o schema "extensions" já existe.
create extension if not exists vector with schema extensions;
create extension if not exists unaccent with schema extensions;

-- Busca por texto que ignora acentos: "formacao" encontra "formação".
-- Primeiro o dicionário unaccent tira o acento, depois o stemmer reduz a palavra à raiz.
create text search configuration public.pt_sem_acento (copy = pg_catalog.portuguese);
alter text search configuration public.pt_sem_acento
  alter mapping for hword, hword_part, word
  with extensions.unaccent, pg_catalog.portuguese_stem;

create text search configuration public.en_sem_acento (copy = pg_catalog.english);
alter text search configuration public.en_sem_acento
  alter mapping for hword, hword_part, word
  with extensions.unaccent, pg_catalog.english_stem;
