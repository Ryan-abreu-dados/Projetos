-- 010 · Fecha a porta para o futuro (teste de segurança de 18/12/2026)
-- O Supabase, por padrão, dá a anon e authenticated acesso total a toda tabela, sequência e função NOVA criada
-- pelo papel postgres no schema public. Hoje tudo foi revogado à mão (004), mas uma migração nova que esquecesse o
-- revoke deixaria o dado aberto para quem tem a chave pública. A partir daqui, o padrão é fechado.
alter default privileges for role postgres in schema public revoke all on tables    from anon, authenticated;
alter default privileges for role postgres in schema public revoke all on sequences from anon, authenticated;
alter default privileges for role postgres in schema public revoke all on functions from anon, authenticated, public;

-- Execute de função para PUBLIC é um padrão do banco inteiro (não só do schema): fecha também.
alter default privileges for role postgres revoke execute on functions from public;
-- Conferido criando uma tabela e uma função de teste (desfeitas): nascem acessíveis só a postgres e service_role.
