-- 011 · Assinantes da newsletter (aviso de artigo novo por e-mail)
-- Quem se inscreve entra como NÃO confirmado. Quando o envio de e-mail estiver ligado (domínio verificado), o primeiro
-- e-mail pede a confirmação; só quem confirmar recebe artigos (confirmação dupla). Nada daqui é lido pelo navegador:
-- só a chave secreta (service_role) executa as funções.
create table public.assinantes (
  id                    bigint generated always as identity primary key,
  email                 text not null unique check (email = lower(email)),
  idioma                text not null check (idioma in ('pt', 'en')),
  consentimento_versao  text not null,
  consentimento_em      timestamptz not null default now(),
  confirmado            boolean not null default false,
  confirmado_em         timestamptz,
  cancelado_em          timestamptz,
  criado_em             timestamptz not null default now()
);
alter table public.assinantes enable row level security;
revoke all on public.assinantes from anon, authenticated;

-- Inscreve (ou reativa) um e-mail, com limite por IP e por dia no total.
create or replace function public.assinar_newsletter(
  p_email text, p_idioma text, p_versao text, p_ip_hash text, p_max_ip_dia int, p_max_global_dia int
)
returns jsonb
language plpgsql
set search_path = public
as $$
declare
  v_dia text := to_char(now() at time zone 'America/Sao_Paulo', 'YYYY-MM-DD');
  v_novo boolean;
begin
  if not consumir_limite('news-ip:' || p_ip_hash, v_dia, p_max_ip_dia) then
    return jsonb_build_object('ok', false, 'motivo', 'ip_dia');
  end if;
  if not consumir_limite('global-news', v_dia, p_max_global_dia) then
    return jsonb_build_object('ok', false, 'motivo', 'global_dia');
  end if;
  insert into assinantes as a (email, idioma, consentimento_versao)
  values (lower(p_email), p_idioma, p_versao)
  on conflict (email) do update
    set idioma = excluded.idioma, consentimento_versao = excluded.consentimento_versao,
        consentimento_em = now(), cancelado_em = null
  returning (a.xmax = 0) into v_novo;
  return jsonb_build_object('ok', true, 'novo', v_novo);
end;
$$;

-- Cancela a inscrição (usado pelo link de cancelar dos e-mails e pelo pedido da pessoa).
create or replace function public.cancelar_newsletter(p_email text)
returns int
language plpgsql
set search_path = public
as $$
declare v_n int;
begin
  update assinantes set cancelado_em = now() where email = lower(p_email) and cancelado_em is null;
  get diagnostics v_n = row_count;
  return v_n;
end;
$$;

-- Para o Ryan ver no painel do Supabase quem pode receber artigos.
create or replace view public.v_assinantes with (security_invoker = true) as
  select email, idioma, confirmado, cancelado_em is null as ativo, criado_em
  from assinantes
  order by criado_em desc;

revoke all on public.v_assinantes from anon, authenticated;
revoke execute on function public.assinar_newsletter(text, text, text, text, int, int) from public, anon, authenticated;
revoke execute on function public.cancelar_newsletter(text) from public, anon, authenticated;
grant execute on function public.assinar_newsletter(text, text, text, text, int, int) to service_role;
grant execute on function public.cancelar_newsletter(text) to service_role;
