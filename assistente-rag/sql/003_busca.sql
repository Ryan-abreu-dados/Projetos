-- 003 · Busca  (as duas funções de busca são TAREFA DO RYAN na Parte 5)
--
-- Aqui ficam só as assinaturas. O corpo de cada função está por escrever: por enquanto ela dá erro,
-- de propósito, para ninguém usar uma busca que ainda não existe.

-- ---------------------------------------------------------------------------------------------
-- 1) Só vetor: os trechos com o sentido mais próximo da pergunta.
-- Dicas:
--   * "<=>" é a distância de cosseno do pgvector. Semelhança = 1 - distância.
--   * filtre pelo idioma (where t.idioma = p_idioma), ordene pela distância e limite a p_limite.
--   * junte com a tabela documentos para trazer rotulo_fonte e url.
-- ---------------------------------------------------------------------------------------------
create or replace function public.buscar_trechos_vetor(
  p_embedding extensions.vector(768),
  p_idioma    text,
  p_limite    int default 5
)
returns table (
  id bigint, documento_id text, secao text, texto text,
  rotulo_fonte text, url text, similaridade real
)
language plpgsql stable
set search_path = public, extensions
as $$
begin
  raise exception 'buscar_trechos_vetor: tarefa do Ryan, corpo ainda não escrito';
end;
$$;

-- ---------------------------------------------------------------------------------------------
-- 2) Híbrida: vetor + texto, fundidas pela posição (Reciprocal Rank Fusion, RRF).
--    score = 1/(k + posição na busca por vetor) + 1/(k + posição na busca por texto)
-- Dicas:
--   * monte duas listas com "with" (CTEs): uma por vetor e outra por texto, cada uma com a posição
--     (row_number() over (order by ...)) e limitada a p_candidatos;
--   * a busca por texto usa t.busca_texto @@ uma tsquery feita de p_consulta com plainto_tsquery,
--     na configuração 'public.pt_sem_acento' (ou 'public.en_sem_acento'), ordenando por ts_rank_cd;
--   * una as duas listas com "full outer join" e some as duas parcelas do score (coalesce para
--     quem aparece em só uma lista);
--   * devolva os p_limite com maior score.
-- ---------------------------------------------------------------------------------------------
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
language plpgsql stable
set search_path = public, extensions
as $$
begin
  raise exception 'buscar_trechos_hibrido: tarefa do Ryan, corpo ainda não escrito';
end;
$$;
