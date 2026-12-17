-- 004 · Identificação, limites, registro e indexação

-- Soma 1 no contador e diz se ainda está dentro do limite. Atômico: duas chamadas
-- ao mesmo tempo nunca contam como uma.
create or replace function public.consumir_limite(p_chave text, p_janela text, p_maximo int)
returns boolean
language sql
set search_path = public
as $$
  insert into limites_uso as l (chave, janela, contagem)
  values (p_chave, p_janela, 1)
  on conflict (chave, janela) do update set contagem = l.contagem + 1
  returning contagem <= p_maximo;
$$;

-- Grava (ou atualiza) o contato e abre uma sessão.
create or replace function public.identificar(
  p_nome text, p_empresa text, p_cargo text, p_email text, p_idioma text,
  p_versao_aviso text, p_token_hash text, p_ip_hash text,
  p_validade_dias int, p_max_ip_dia int, p_max_global_dia int
)
returns jsonb
language plpgsql
set search_path = public
as $$
declare
  v_dia  text := to_char(now() at time zone 'America/Sao_Paulo', 'YYYY-MM-DD');
  v_id   bigint;
  v_novo boolean;
begin
  if not consumir_limite('ident-ip:' || p_ip_hash, v_dia, p_max_ip_dia) then
    return jsonb_build_object('ok', false, 'motivo', 'ip_dia');
  end if;
  if not consumir_limite('global-ident', v_dia, p_max_global_dia) then
    return jsonb_build_object('ok', false, 'motivo', 'global_dia');
  end if;

  insert into contatos as c (email, nome, empresa, cargo, idioma, consentimento_versao)
  values (lower(p_email), p_nome, p_empresa, p_cargo, p_idioma, p_versao_aviso)
  on conflict (email) do update
    set nome = excluded.nome, empresa = excluded.empresa, cargo = excluded.cargo,
        idioma = excluded.idioma, consentimento_versao = excluded.consentimento_versao,
        consentimento_em = now(), atualizado_em = now()
  returning c.id, (c.xmax = 0) into v_id, v_novo;   -- xmax = 0 só em linha recém-criada

  insert into sessoes (contato_id, token_hash, expira_em)
  values (v_id, p_token_hash, now() + make_interval(days => p_validade_dias));

  return jsonb_build_object('ok', true, 'contato_id', v_id, 'novo', v_novo);
end;
$$;

-- Confere a sessão e os limites de uma pergunta, numa chamada só.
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

  return jsonb_build_object(
    'ok', true, 'contato_id', v_contato, 'sessao_id', v_sessao,
    'restantes', greatest(p_max_contato_dia - v_usadas, 0));
end;
$$;

-- Grava uma pergunta e o que aconteceu com ela.
create or replace function public.registrar_pergunta(p jsonb)
returns bigint
language sql
set search_path = public
as $$
  insert into perguntas_log (
    contato_id, sessao_id, idioma, pergunta, situacao, resposta, fontes, trechos,
    similaridade_max, ms_total, ms_embedding, ms_busca, ms_llm,
    tokens_entrada, tokens_saida, modelo, versao_regras)
  values (
    (p->>'contato_id')::bigint, (p->>'sessao_id')::bigint, p->>'idioma', p->>'pergunta',
    p->>'situacao', p->>'resposta',
    coalesce(p->'fontes', '[]'::jsonb), coalesce(p->'trechos', '[]'::jsonb),
    (p->>'similaridade_max')::real, (p->>'ms_total')::int, (p->>'ms_embedding')::int,
    (p->>'ms_busca')::int, (p->>'ms_llm')::int,
    (p->>'tokens_entrada')::int, (p->>'tokens_saida')::int, p->>'modelo', p->>'versao_regras')
  returning id;
$$;

-- Indexação: troca um documento inteiro (dados + trechos) de uma vez. Se algo falhar, nada muda.
create or replace function public.substituir_documento(p_doc jsonb, p_trechos jsonb)
returns int
language plpgsql
set search_path = public, extensions
as $$
declare
  v_n int;
begin
  insert into documentos (id, idioma, fonte, titulo, rotulo_fonte, url, privado, hash, atualizado_em)
  values (p_doc->>'id', p_doc->>'idioma', p_doc->>'fonte', p_doc->>'titulo',
          p_doc->>'rotulo_fonte', p_doc->>'url',
          coalesce((p_doc->>'privado')::boolean, false), p_doc->>'hash', now())
  on conflict (id) do update
    set idioma = excluded.idioma, fonte = excluded.fonte, titulo = excluded.titulo,
        rotulo_fonte = excluded.rotulo_fonte, url = excluded.url, privado = excluded.privado,
        hash = excluded.hash, atualizado_em = now();

  delete from trechos where documento_id = p_doc->>'id';

  insert into trechos (documento_id, ordem, secao, texto, idioma, embedding)
  select p_doc->>'id', (t->>'ordem')::int, t->>'secao', t->>'texto', p_doc->>'idioma',
         (t->'embedding')::text::vector(768)
  from jsonb_array_elements(p_trechos) as t;

  get diagnostics v_n = row_count;
  return v_n;
end;
$$;

-- Indexação: o que já está no banco (para comparar os hashes) e remoção do que saiu da base.
create or replace function public.listar_documentos()
returns table (id text, hash text)
language sql stable
set search_path = public
as $$ select id, hash from documentos order by id; $$;

create or replace function public.remover_documentos(p_ids text[])
returns int
language plpgsql
set search_path = public
as $$
declare v_n int;
begin
  delete from documentos where id = any(p_ids);
  get diagnostics v_n = row_count;
  return v_n;
end;
$$;
