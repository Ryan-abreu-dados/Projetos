\set ON_ERROR_STOP 1
-- vetores falsos: e1 perto de (1,0,..), e2 perto de (0,1,..)
create or replace function pg_temp.v(a float, b float) returns extensions.vector language sql as
$$ select ('[' || a || ',' || b || repeat(',0', 766) || ']')::extensions.vector $$;
select substituir_documento(
 '{"id":"pt/projeto-cdc","idioma":"pt","fonte":"site","titulo":"Projeto CDC","rotulo_fonte":"Projeto · CDC","url":"/projetos/x/","hash":"h1"}',
 jsonb_build_array(
   jsonb_build_object('ordem',1,'secao','Resumo','texto','Replicação de dados com CDC no PostgreSQL usando replicação lógica.','embedding', (pg_temp.v(1,0)::text)::jsonb),
   jsonb_build_object('ordem',2,'secao','Formação','texto','Curso técnico concluído. Formação em andamento.','embedding', (pg_temp.v(0,1)::text)::jsonb))) as trechos_inseridos;
select substituir_documento(
 '{"id":"pt/projeto-cdc","idioma":"pt","fonte":"site","titulo":"Projeto CDC","rotulo_fonte":"Projeto · CDC","url":"/projetos/x/","hash":"h2"}',
 jsonb_build_array(
   jsonb_build_object('ordem',1,'secao','Resumo','texto','Replicação de dados com CDC no PostgreSQL usando replicação lógica.','embedding', (pg_temp.v(1,0)::text)::jsonb),
   jsonb_build_object('ordem',2,'secao','Formação','texto','Curso técnico concluído. Formação em andamento.','embedding', (pg_temp.v(0,1)::text)::jsonb))) as de_novo;
select count(*) as total_trechos from trechos;
select * from listar_documentos();
\echo -- vetor
select id, secao, similaridade from buscar_trechos_vetor(pg_temp.v(0.9,0.1), 'pt', 5);
\echo -- hibrida: vetor aponta para Resumo, texto (sem acento) aponta para Formacao
select id, secao, similaridade, pos_vetor, pos_texto, score from buscar_trechos_hibrido(pg_temp.v(0.9,0.1), 'qual a formacao dele?', 'pt');
\echo -- hibrida com pergunta so de stopwords
select count(*) from buscar_trechos_hibrido(pg_temp.v(0.9,0.1), 'o que e', 'pt');
\echo -- identificar
select identificar('Ana','Emp','RH','Ana@Ex.com','pt','2026-11-v1','hash1','ip1',7,2,100);
select identificar('Ana B','Emp','RH','ana@ex.com','pt','2026-11-v1','hash2','ip1',7,2,100);
select identificar('Zé','Emp','RH','ze@ex.com','pt','2026-11-v1','hash3','ip1',7,2,100);
select count(*) contatos from contatos; select count(*) sessoes from sessoes;
\echo -- autorizar
select autorizar_pergunta('hash1','ip1',3,5,30,300);
select autorizar_pergunta('hash1','ip1',3,5,30,300);
select autorizar_pergunta('hash1','ip1',3,5,30,300);
select autorizar_pergunta('hash1','ip1',3,5,30,300);
select autorizar_pergunta('nada','ip1',3,5,30,300);
select registrar_pergunta('{"contato_id":1,"sessao_id":1,"idioma":"pt","pergunta":"oi","situacao":"saudacao","resposta":"olá","ms_total":12}');
select nome, pergunta, situacao from v_conversas; select * from v_resumo_diario;
select manutencao(); select apagar_contato('ANA@ex.com'); select count(*) log_restante from perguntas_log;
select remover_documentos(array['pt/projeto-cdc']); select count(*) from trechos;
