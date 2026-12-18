-- 009 · Formulário com instituição e cargo opcionais (D6, revisão de 18/12/2026)
-- Nome e e-mail continuam obrigatórios. A coluna `empresa` passa a guardar a "instituição"
-- (empresa, escola, faculdade). Ela e o cargo podem ficar vazios (null).
-- `instituicao_chave` é a versão unificada da instituição, calculada pelo próprio banco:
-- sem acento, minúscula e com espaços normalizados. Assim "FATEC", "fatec" e " Fatec " contam juntos.
alter table public.contatos alter column empresa drop not null;
alter table public.contatos alter column cargo   drop not null;

alter table public.contatos add column instituicao_chave text generated always as (
  nullif(
    regexp_replace(
      lower(translate(btrim(empresa),
        'ÁÀÂÃÄáàâãäÉÈÊËéèêëÍÌÎÏíìîïÓÒÔÕÖóòôõöÚÙÛÜúùûüÇçÑñ',
        'AAAAAaaaaaEEEEeeeeIIIIiiiiOOOOOoooooUUUUuuuuCcNn')),
      '\s+', ' ', 'g'),
    '')
) stored;

-- Para o Ryan ver quais instituições apareceram e decidir quais entram na lista de sugestões do site.
create or replace view public.v_instituicoes with (security_invoker = true) as
  select instituicao_chave,
         min(empresa)   as exemplo_escrito,
         count(*)       as pessoas,
         max(criado_em) as ultima_vez
  from contatos
  where instituicao_chave is not null
  group by instituicao_chave
  order by pessoas desc, ultima_vez desc;

revoke all on public.v_instituicoes from anon, authenticated;
