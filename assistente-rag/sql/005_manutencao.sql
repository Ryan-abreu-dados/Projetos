-- 005 · Limpeza, pedidos de exclusão, visões para o Ryan e permissões

-- Roda uma vez por dia (tarefa agendada da Vercel).
create or replace function public.manutencao()
returns jsonb
language plpgsql
set search_path = public
as $$
declare
  v_sessoes int; v_contadores int; v_contatos int;
begin
  delete from sessoes where expira_em < now() - interval '1 day';
  get diagnostics v_sessoes = row_count;

  delete from limites_uso
  where janela < to_char((now() at time zone 'America/Sao_Paulo') - interval '2 days', 'YYYY-MM-DD');
  get diagnostics v_contadores = row_count;

  -- Decisão D29: 12 meses sem atividade apagam o contato e as perguntas dele.
  delete from contatos c
  where greatest(
          c.atualizado_em,
          coalesce((select max(p.criado_em) from perguntas_log p where p.contato_id = c.id),
                   c.atualizado_em)
        ) < now() - interval '12 months';
  get diagnostics v_contatos = row_count;

  return jsonb_build_object(
    'sessoes_apagadas', v_sessoes,
    'contadores_apagados', v_contadores,
    'contatos_apagados', v_contatos);
end;
$$;

-- Pedido de exclusão (LGPD): apaga o contato, as sessões e as perguntas dele.
create or replace function public.apagar_contato(p_email text)
returns int
language plpgsql
set search_path = public
as $$
declare v_n int;
begin
  delete from contatos where email = lower(p_email);
  get diagnostics v_n = row_count;
  return v_n;
end;
$$;

-- Para o Ryan ler no painel do Supabase.
create or replace view public.v_conversas with (security_invoker = true) as
  select p.criado_em, c.nome, c.empresa, c.cargo, c.email,
         p.idioma, p.pergunta, p.situacao, p.resposta, p.similaridade_max, p.ms_total
  from perguntas_log p
  join contatos c on c.id = p.contato_id
  order by p.criado_em desc;

create or replace view public.v_resumo_diario with (security_invoker = true) as
  select (criado_em at time zone 'America/Sao_Paulo')::date as dia,
         count(*)                                           as perguntas,
         count(distinct contato_id)                         as pessoas,
         count(*) filter (where situacao = 'respondida')    as respondidas,
         count(*) filter (where situacao in ('sem_informacao', 'sem_contexto')) as sem_resposta,
         count(*) filter (where situacao like 'bloqueada%') as bloqueadas,
         count(*) filter (where situacao like 'erro%' or situacao = 'saida_invalida') as erros,
         round(avg(ms_total))                               as ms_medio
  from perguntas_log
  group by 1
  order by 1 desc;

-- Permissões: o navegador nunca fala com o banco. Só a chave secreta (papel service_role) entra.
alter table public.documentos    enable row level security;
alter table public.trechos       enable row level security;
alter table public.contatos      enable row level security;
alter table public.sessoes       enable row level security;
alter table public.perguntas_log enable row level security;
alter table public.limites_uso   enable row level security;
-- Nenhuma policy é criada: com RLS ligado e sem policy, anon e authenticated não leem nada.

revoke all on all tables in schema public from anon, authenticated;
revoke execute on all functions in schema public from public, anon, authenticated;
grant execute on all functions in schema public to service_role;
