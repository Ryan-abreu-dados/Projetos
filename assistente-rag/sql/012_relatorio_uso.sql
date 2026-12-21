-- 012: relatório de uso do assistente (só leitura). Sem e-mails nem nomes: só contagens e as perguntas feitas.
-- Rodar: select relatorio_uso(7);   (últimos 7 dias)
create or replace function public.relatorio_uso(p_dias int default 7)
returns jsonb
language sql
stable
security definer
set search_path = public
as $$
  with p as (
    select * from perguntas_log where criado_em >= now() - make_interval(days => greatest(p_dias, 1))
  )
  select jsonb_build_object(
    'dias', greatest(p_dias, 1),
    'contatos_novos', (select count(*) from contatos where criado_em >= now() - make_interval(days => greatest(p_dias, 1))),
    'contatos_com_pergunta', (select count(distinct contato_id) from p),
    'perguntas_total', (select count(*) from p),
    'por_situacao', coalesce((select jsonb_object_agg(situacao, n) from (select situacao, count(*) n from p group by 1) s), '{}'::jsonb),
    'por_modelo', coalesce((select jsonb_object_agg(coalesce(modelo,'(sem modelo)'), n) from (select modelo, count(*) n from p group by 1) s), '{}'::jsonb),
    'tempo_ms', (select jsonb_build_object('mediana', percentile_cont(0.5) within group (order by ms_total), 'p95', percentile_cont(0.95) within group (order by ms_total)) from p where ms_total is not null),
    'tokens', (select jsonb_build_object('entrada', coalesce(sum(tokens_entrada),0), 'saida', coalesce(sum(tokens_saida),0)) from p),
    'mais_perguntadas', coalesce((select jsonb_agg(jsonb_build_object('pergunta', q, 'vezes', n) order by n desc) from (select lower(trim(pergunta)) q, count(*) n from p group by 1 order by 2 desc limit 15) s), '[]'::jsonb),
    'sem_resposta', coalesce((select jsonb_agg(jsonb_build_object('pergunta', pergunta, 'situacao', situacao, 'similaridade', similaridade_max) order by criado_em desc) from (select * from p where situacao in ('sem_informacao','sem_contexto') order by criado_em desc limit 25) s), '[]'::jsonb),
    'barradas', coalesce((select jsonb_agg(jsonb_build_object('pergunta', pergunta, 'situacao', situacao) order by criado_em desc) from (select * from p where situacao like 'bloqueada%' order by criado_em desc limit 25) s), '[]'::jsonb),
    'respondidas_baixa_similaridade', coalesce((select jsonb_agg(jsonb_build_object('pergunta', pergunta, 'resposta', left(resposta, 160), 'similaridade', similaridade_max) order by similaridade_max) from (select * from p where situacao = 'respondida' order by similaridade_max asc limit 10) s), '[]'::jsonb),
    'erros', (select count(*) from p where situacao in ('erro_llm','erro_interno','saida_invalida'))
  );
$$;

revoke all on function public.relatorio_uso(int) from public, anon, authenticated;
grant execute on function public.relatorio_uso(int) to service_role;
