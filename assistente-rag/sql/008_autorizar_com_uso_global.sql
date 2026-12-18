-- 008 · autorizar_pergunta também devolve o uso global do dia (aviso de cota, D32)
-- A API compara `global_usadas` com 80% do teto para avisar o Ryan uma vez por dia.
create or replace function public.autorizar_pergunta(
  p_token_hash text, p_ip_hash text,
  p_max_contato_dia int, p_max_ip_min int, p_max_ip_dia int, p_max_global_dia int
)
returns jsonb
language plpgsql
set search_path = public
as $$
declare
  v_agora   timestamp := now() at time zone 'America/Sao_Paulo';
  v_dia     text := to_char(v_agora, 'YYYY-MM-DD');
  v_minuto  text := to_char(v_agora, 'YYYY-MM-DD"T"HH24:MI');
  v_sessao  bigint;
  v_contato bigint;
  v_bloq    boolean;
  v_usadas  int;
  v_global  int;
begin
  select s.id, s.contato_id, c.bloqueado
    into v_sessao, v_contato, v_bloq
  from sessoes s
  join contatos c on c.id = s.contato_id
  where s.token_hash = p_token_hash and s.expira_em > now();

  if v_sessao is null or v_bloq then
    return jsonb_build_object('ok', false, 'motivo', 'nao_identificado');
  end if;
  if not consumir_limite('ip-min:' || p_ip_hash, v_minuto, p_max_ip_min) then
    return jsonb_build_object('ok', false, 'motivo', 'ip_minuto');
  end if;
  if not consumir_limite('ip-dia:' || p_ip_hash, v_dia, p_max_ip_dia) then
    return jsonb_build_object('ok', false, 'motivo', 'ip_dia');
  end if;
  if not consumir_limite('contato:' || v_contato, v_dia, p_max_contato_dia) then
    return jsonb_build_object('ok', false, 'motivo', 'contato_dia');
  end if;
  if not consumir_limite('global-chat', v_dia, p_max_global_dia) then
    return jsonb_build_object('ok', false, 'motivo', 'global_dia');
  end if;

  select contagem into v_usadas
  from limites_uso where chave = 'contato:' || v_contato and janela = v_dia;
  select contagem into v_global
  from limites_uso where chave = 'global-chat' and janela = v_dia;

  return jsonb_build_object(
    'ok', true, 'contato_id', v_contato, 'sessao_id', v_sessao,
    'restantes', greatest(p_max_contato_dia - v_usadas, 0),
    'global_usadas', v_global);
end;
$$;
