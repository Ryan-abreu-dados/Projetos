-- 006 · Índices nas chaves estrangeiras (aviso de desempenho do verificador do Supabase)
-- Ajudam a apagar contatos e sessões (limpeza diária e pedido de exclusão) sem varrer a tabela inteira.
create index if not exists sessoes_contato_idx on public.sessoes (contato_id);
create index if not exists perguntas_log_sessao_idx on public.perguntas_log (sessao_id);
