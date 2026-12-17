-- 003 · Busca
-- As duas funções foram escritas pelo Claude a pedido do Ryan (ele preferiu assim para fechar a Parte 5).
-- Os comentários explicam cada passo. Texto de referência: docs/assistente-rag/sql/003_busca.sql do repositório do site.

-- Só vetor: os trechos com o sentido mais próximo da pergunta.
-- "<=>" é a distância de cosseno do pgvector; semelhança = 1 - distância.
create or replace function public.buscar_trechos_vetor(
  p_embedding extensions.vector(768),
  p_idioma    text,
  p_limite    int default 5
)
returns table (
  id bigint, documento_id text, secao text, texto text,
  rotulo_fonte text, url text, similaridade real
)
language sql stable
set search_path = public, extensions
as $$
  select t.id, t.documento_id, t.secao, t.texto, d.rotulo_fonte, d.url,
         (1 - (t.embedding <=> p_embedding))::real
  from trechos t
  join documentos d on d.id = t.documento_id
  where t.idioma = p_idioma
  order by t.embedding <=> p_embedding
  limit p_limite;
$$;

-- Híbrida: vetor + texto, fundidas pela posição (Reciprocal Rank Fusion).
-- score = 1/(k + posição na busca por vetor) + 1/(k + posição na busca por texto)
create or replace function public.buscar_trechos_hibrido(
  p_embedding  extensions.vector(768),
  p_consulta   text,
  p_idioma     text,
  p_limite     int default 5,
  p_candidatos int default 20,
  p_k          int default 60
)
returns table (
  id bigint, documento_id text, secao text, texto text,
  rotulo_fonte text, url text, similaridade real,
  pos_vetor int, pos_texto int, score real
)
language sql stable
set search_path = public, extensions
as $$
  with vetor as (
    select t.id, row_number() over (order by t.embedding <=> p_embedding) as pos
    from trechos t
    where t.idioma = p_idioma
    order by t.embedding <=> p_embedding
    limit p_candidatos
  ),
  consulta as (
    -- plainto_tsquery junta as palavras com "E" (&). Trocamos por "OU" (|):
    -- uma pergunta inteira quase nunca tem todas as palavras no mesmo trecho.
    select replace(
             plainto_tsquery(
               case when p_idioma = 'pt' then 'public.pt_sem_acento'::regconfig
                    else 'public.en_sem_acento'::regconfig end,
               p_consulta)::text,
             '&', '|')::tsquery as q
  ),
  texto as (
    select t.id,
           row_number() over (order by ts_rank_cd(t.busca_texto, c.q) desc, t.id) as pos
    from trechos t, consulta c
    where t.idioma = p_idioma
      and t.busca_texto @@ c.q
    order by pos
    limit p_candidatos
  ),
  fusao as (
    select coalesce(v.id, x.id) as id,
           v.pos as pos_vetor,
           x.pos as pos_texto,
           coalesce(1.0 / (p_k + v.pos), 0) + coalesce(1.0 / (p_k + x.pos), 0) as score
    from vetor v
    full outer join texto x on x.id = v.id
  )
  select t.id, t.documento_id, t.secao, t.texto, d.rotulo_fonte, d.url,
         (1 - (t.embedding <=> p_embedding))::real,
         f.pos_vetor::int, f.pos_texto::int, f.score::real
  from fusao f
  join trechos t on t.id = f.id
  join documentos d on d.id = t.documento_id
  order by f.score desc, t.id
  limit p_limite;
$$;
