
-- ===============================================================
-- FULL DATABASE SETUP (public raw -> trusted curated -> analytics)
-- DDL + ETL FUNCTIONS (idempotent). PostgreSQL 13+.
-- ===============================================================

-- ======================
-- SCHEMAS
-- ======================
CREATE SCHEMA IF NOT EXISTS trusted;
CREATE SCHEMA IF NOT EXISTS analytics;

-- ======================
-- PUBLIC (RAW) TABLES
-- ======================
-- Nota: esses esquemas "raw_*" são sugeridos para staging.
-- Caso você já tenha outras tabelas no schema public, mantenha ambas.

CREATE TABLE IF NOT EXISTS public.raw_dados_clientes (
  cd_cliente              text,
  ds_prod                 text,
  ds_lin_rec              text,
  cidade                  text,
  ds_cnae                 text,
  ds_segmento             text,
  ds_subsegmento          text,
  fat_faixa               text,
  marca_totvs             text,
  modal_comerc            text,
  pais                    text,
  periodicidade           text,
  situacao_contrato       text,
  uf                      text,
  vl_total_contrato       text,
  dt_assinatura_contrato  text,
  ingest_ts               timestamp DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.raw_mrr (
  cd_cliente text,
  mrr_12m    text,
  ingest_ts  timestamp DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.raw_telemetria_cliente_dia (
  cd_cliente text,
  dt         text,
  events     text,
  dur_total  text,
  ingest_ts  timestamp DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.raw_tickets (
  codigo_organizacao text,
  nome_grupo         text,
  tipo_ticket        text,
  status_ticket      text,
  dt_criacao         text,
  dt_atualizacao     text,
  bk_ticket          text,
  prioridade_ticket  text,
  cd_cliente         text,
  ingest_ts          timestamp DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.raw_nps_relacional (
  respondedat   text,
  cd_cliente    text,
  resposta_nps  text,
  resposta_unidade text,
  nota_suptec_agilidade   text,
  nota_suptec_atendimento text,
  nota_comercial          text,
  nota_custos             text,
  nota_admfin_atendimento text,
  nota_software           text,
  nota_software_atualizacao text,
  ingest_ts timestamp DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.raw_nps_transacional_aquisicao (
  cd_cliente   text,
  dt_resposta  text,
  nota_nps     text,
  nota_agilidade text,
  nota_conhecimento text,
  nota_custo      text,
  nota_facilidade text,
  nota_flexibilidade text,
  ingest_ts timestamp DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.raw_nps_transacional_implantacao (
  cd_cliente   text,
  dt_resposta  text,
  nota_nps     text,
  nota_metodologia text,
  nota_gestao  text,
  nota_conhecimento text,
  nota_qualidade text,
  nota_comunicacao text,
  nota_prazos   text,
  ingest_ts timestamp DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.raw_nps_transacional_onboarding (
  cd_cliente   text,
  dt_resposta  text,
  nota_onboarding text,
  nota_atendimento text,
  nota_tempo_onboarding text,
  nota_clareza_acesso text,
  nota_clareza_informacoes text,
  nota_expectativa_atendida text,
  ingest_ts timestamp DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.raw_nps_transacional_produto (
  dt_resposta  text,
  linha_de_produto text,
  nm_produto   text,
  nota         text,
  cd_cliente   text,
  ingest_ts timestamp DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.raw_nps_transacional_suporte (
  ticket                text,
  resposta_nps          text,
  grupo_nps             text,
  nota_conhecimento_agente text,
  nota_solucao          text,
  nota_temporetorno     text,
  nota_facilidade       text,
  nota_satisfacao       text,
  cd_cliente            text,
  ingest_ts timestamp DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.raw_historico (
  nr_proposta    text,
  item_proposta  text,
  dt_upload      text,
  hospedagem     text,
  cd_cliente     text,
  fat_faixa      text,
  cd_prod        text,
  qtd            text,
  meses_bonif    text,
  vl_pct_desc_temp text,
  vl_pct_desconto text,
  prc_unitario   text,
  vl_desconto_temporario text,
  vl_total       text,
  vl_full        text,
  vl_desconto    text,
  ingest_ts      timestamp DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.raw_contratacoes_12m (
  cd_cliente     text,
  qtd_contratacoes_12m text,
  vlr_contratacoes_12m text,
  ingest_ts timestamp DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.raw_clientes_desde (
  cd_cliente    text,
  cliente_desde text,
  ingest_ts timestamp DEFAULT now()
);

-- ======================
-- TRUSTED (CURATED) TABLES
-- ======================
CREATE TABLE IF NOT EXISTS trusted.etl_control (
  job_name text PRIMARY KEY,
  last_dt  date
);

CREATE TABLE IF NOT EXISTS trusted.dados_clientes (
  cd_cliente              varchar,
  ds_prod                 text,
  ds_lin_rec              text,
  cidade                  text,
  ds_cnae                 text,
  ds_segmento             text,
  ds_subsegmento          text,
  fat_faixa               text,
  marca_totvs             text,
  modal_comerc            text,
  pais                    bigint,
  periodicidade           text,
  situacao_contrato       text,
  uf                      char(2),
  vl_total_contrato       numeric,
  dt_assinatura_contrato  timestamp,
  updated_at              timestamp DEFAULT now(),
  PRIMARY KEY (cd_cliente)
);

CREATE TABLE IF NOT EXISTS trusted.mrr (
  cd_cliente varchar PRIMARY KEY,
  mrr_12m    numeric,
  updated_at timestamp DEFAULT now()
);

CREATE TABLE IF NOT EXISTS trusted.telemetria_cliente_dia (
  cd_cliente varchar,
  dt         date,
  events     bigint,
  dur_total  numeric,
  updated_at timestamp DEFAULT now(),
  PRIMARY KEY (cd_cliente, dt)
);

CREATE TABLE IF NOT EXISTS trusted.tickets (
  codigo_organizacao varchar,
  nome_grupo         varchar,
  tipo_ticket        varchar,
  status_ticket      varchar,
  dt_criacao         timestamp,
  dt_atualizacao     timestamp,
  bk_ticket          bigint PRIMARY KEY,
  prioridade_ticket  varchar,
  cd_cliente         varchar,
  updated_at         timestamp DEFAULT now()
);

CREATE TABLE IF NOT EXISTS trusted.nps_relacional (
  respondedat   timestamp,
  cd_cliente    varchar,
  resposta_nps  integer,
  resposta_unidade varchar,
  nota_suptec_agilidade   integer,
  nota_suptec_atendimento integer,
  nota_comercial          integer,
  nota_custos             integer,
  nota_admfin_atendimento integer,
  nota_software           integer,
  nota_software_atualizacao integer,
  updated_at timestamp DEFAULT now(),
  PRIMARY KEY (cd_cliente, respondedat)
);

CREATE TABLE IF NOT EXISTS trusted.nps_transacional_aquisicao (
  cd_cliente   varchar,
  dt_resposta  timestamp,
  nota_nps     integer,
  nota_agilidade integer,
  nota_conhecimento integer,
  nota_custo    integer,
  nota_facilidade integer,
  nota_flexibilidade integer,
  updated_at timestamp DEFAULT now(),
  PRIMARY KEY (cd_cliente, dt_resposta)
);

CREATE TABLE IF NOT EXISTS trusted.nps_transacional_implantacao (
  cd_cliente   varchar,
  dt_resposta  timestamp,
  nota_nps     integer,
  nota_metodologia integer,
  nota_gestao  integer,
  nota_conhecimento integer,
  nota_qualidade integer,
  nota_comunicacao integer,
  nota_prazos integer,
  updated_at timestamp DEFAULT now(),
  PRIMARY KEY (cd_cliente, dt_resposta)
);

CREATE TABLE IF NOT EXISTS trusted.nps_transacional_onboarding (
  dt_resposta  timestamp,
  cd_cliente   varchar,
  nota_onboarding integer,
  nota_atendimento integer,
  nota_tempo_onboarding integer,
  nota_clareza_acesso integer,
  nota_clareza_informacoes integer,
  nota_expectativa_atendida integer,
  updated_at timestamp DEFAULT now(),
  PRIMARY KEY (cd_cliente, dt_resposta)
);

CREATE TABLE IF NOT EXISTS trusted.nps_transacional_produto (
  dt_resposta  timestamp,
  linha_de_produto text,
  nm_produto   text,
  nota         integer,
  cd_cliente   varchar,
  updated_at timestamp DEFAULT now(),
  PRIMARY KEY (cd_cliente, dt_resposta, nm_produto)
);

CREATE TABLE IF NOT EXISTS trusted.nps_transacional_suporte (
  ticket                bigint PRIMARY KEY,
  resposta_nps          integer,
  grupo_nps             varchar,
  nota_conhecimento_agente integer,
  nota_solucao          integer,
  nota_temporetorno     integer,
  nota_facilidade       integer,
  nota_satisfacao       integer,
  cd_cliente            varchar,
  updated_at timestamp DEFAULT now()
);

CREATE TABLE IF NOT EXISTS trusted.historico (
  nr_proposta    text,
  item_proposta  bigint,
  dt_upload      timestamp,
  hospedagem     text,
  cd_cliente     varchar,
  fat_faixa      text,
  cd_prod        text,
  qtd            bigint,
  meses_bonif    text,
  vl_pct_desc_temp numeric,
  vl_pct_desconto  numeric,
  prc_unitario   numeric,
  vl_desconto_temporario numeric,
  vl_total       numeric,
  vl_full        numeric,
  vl_desconto    numeric,
  updated_at     timestamp DEFAULT now(),
  PRIMARY KEY (nr_proposta, item_proposta)
);

CREATE TABLE IF NOT EXISTS trusted.contratacoes_ultimos_12_meses (
  cd_cliente varchar PRIMARY KEY,
  qtd_contratacoes_12m bigint,
  vlr_contratacoes_12m numeric,
  updated_at timestamp DEFAULT now()
);

CREATE TABLE IF NOT EXISTS trusted.clientes_desde (
  cd_cliente varchar PRIMARY KEY,
  cliente_desde timestamp,
  updated_at timestamp DEFAULT now()
);

-- ======================
-- ANALYTICS TABLES (CONFORME LISTA)
-- ======================
CREATE TABLE IF NOT EXISTS analytics.trend_mensal (
  mes date PRIMARY KEY,
  churn_logos_pct numeric,
  revenue_churn   numeric,
  grr_pct         numeric,
  nrr_pct         numeric,
  mrr_total       numeric,
  clientes_ativos integer
);

CREATE TABLE IF NOT EXISTS analytics.mrr_waterfall (
  ordem integer PRIMARY KEY,
  etapa text,
  valor numeric
);

CREATE TABLE IF NOT EXISTS analytics.summary_risco (
  fat_faixa text,
  risco     text,
  risco_ord integer,
  clientes  integer,
  mrr_total numeric,
  pct_clientes numeric,
  pct_mrr   numeric
);

CREATE TABLE IF NOT EXISTS analytics.nps_por_risco (
  risco text PRIMARY KEY,
  risco_ord integer,
  nps_med numeric
);

CREATE TABLE IF NOT EXISTS analytics.renovacao_janela (
  janela text PRIMARY KEY,
  clientes integer,
  mrr_total numeric
);

CREATE TABLE IF NOT EXISTS analytics.queue_priorizada (
  prioridade integer,
  cd_cliente varchar,
  mrr numeric,
  risk_score numeric,
  risk_cluster varchar,
  dias_para_renovacao integer,
  uso_30d numeric,
  tickets_30d integer,
  nps_med numeric,
  playbook_recomendado text
);

CREATE TABLE IF NOT EXISTS analytics.risk_scores (
  cd_cliente varchar PRIMARY KEY,
  risk_score numeric,
  risk_cluster varchar,
  updated_at timestamp DEFAULT now()
);

CREATE TABLE IF NOT EXISTS analytics.clusters (
  cluster_id integer PRIMARY KEY,
  clientes integer,
  mrr_total numeric,
  fat_faixa_top text
);

CREATE TABLE IF NOT EXISTS analytics.clusters_labels (
  cd_cliente varchar PRIMARY KEY,
  cluster_id integer,
  updated_at timestamp DEFAULT now()
);

CREATE TABLE IF NOT EXISTS analytics.features_churn (
  cd_cliente varchar,
  dt_ref date,
  mrr numeric,
  uso_30d numeric,
  uso_60d numeric,
  uso_90d numeric,
  uso_delta_30_60 numeric,
  tickets_30d integer,
  tickets_60d integer,
  tickets_90d integer,
  nps_avg numeric,
  nps_min integer,
  nps_ult integer,
  tempo_contrato_meses integer,
  fat_faixa_num integer,
  uf varchar,
  fat_faixa text,
  segmento text,
  subsegmento text,
  updated_at timestamp,
  PRIMARY KEY (cd_cliente, dt_ref)
);

CREATE TABLE IF NOT EXISTS analytics.labels_churn (
  cd_cliente varchar PRIMARY KEY,
  y integer NOT NULL,
  source text,
  rule text,
  updated_at timestamp DEFAULT now()
);

CREATE TABLE IF NOT EXISTS analytics.kpis_summary (
  dt_ref date PRIMARY KEY,
  churn_logos_pct numeric,
  revenue_churn numeric,
  grr_pct numeric,
  nrr_pct numeric,
  receita_em_risco numeric,
  clientes_em_risco integer,
  save_rate_pct numeric
);

CREATE TABLE IF NOT EXISTS analytics.model_churn_registry (
  model_name text,
  version integer,
  created_at timestamp DEFAULT now(),
  algo text,
  hyperparams jsonb,
  PRIMARY KEY (model_name, version)
);

CREATE TABLE IF NOT EXISTS analytics.model_churn_coeffs (
  model_name text,
  version integer,
  feature_name text,
  coeff numeric,
  PRIMARY KEY (model_name, version, feature_name)
);

-- ======================
-- SUPPORTING VIEWS
-- ======================
CREATE OR REPLACE VIEW analytics.v_features_latest AS
SELECT DISTINCT ON (cd_cliente) *
FROM analytics.features_churn
ORDER BY cd_cliente, dt_ref DESC;

-- ======================
-- HELPER: SAFE CASTERS
-- ======================
CREATE OR REPLACE FUNCTION trusted._to_num(p text) RETURNS numeric AS $$
BEGIN
  RETURN NULLIF(regexp_replace(p, '[^0-9\.\-]', '', 'g'), '')::numeric;
END;
$$ LANGUAGE plpgsql IMMUTABLE;

CREATE OR REPLACE FUNCTION trusted._to_int(p text) RETURNS integer AS $$
BEGIN
  RETURN NULLIF(regexp_replace(p, '[^0-9\-\+]', '', 'g'), '')::int;
END;
$$ LANGUAGE plpgsql IMMUTABLE;

CREATE OR REPLACE FUNCTION trusted._to_bigint(p text) RETURNS bigint AS $$
BEGIN
  RETURN NULLIF(regexp_replace(p, '[^0-9\-\+]', '', 'g'), '')::bigint;
END;
$$ LANGUAGE plpgsql IMMUTABLE;

CREATE OR REPLACE FUNCTION trusted._to_ts(p text) RETURNS timestamp AS $$
DECLARE r timestamp;
BEGIN
  BEGIN
    r := p::timestamp;
  EXCEPTION WHEN others THEN
    r := NULL;
  END;
  RETURN r;
END;
$$ LANGUAGE plpgsql IMMUTABLE;

CREATE OR REPLACE FUNCTION trusted._to_date(p text) RETURNS date AS $$
DECLARE r date;
BEGIN
  BEGIN
    r := p::date;
  EXCEPTION WHEN others THEN
    r := NULL;
  END;
  RETURN r;
END;
$$ LANGUAGE plpgsql IMMUTABLE;

-- ======================
-- ETL: PUBLIC -> TRUSTED (UPSERTS)
-- ======================

CREATE OR REPLACE FUNCTION trusted.refresh_dados_clientes() RETURNS void AS $$
BEGIN
  INSERT INTO trusted.dados_clientes (
    cd_cliente, ds_prod, ds_lin_rec, cidade, ds_cnae, ds_segmento, ds_subsegmento,
    fat_faixa, marca_totvs, modal_comerc, pais, periodicidade, situacao_contrato,
    uf, vl_total_contrato, dt_assinatura_contrato, updated_at
  )
  SELECT
    trim(cd_cliente),
    ds_prod, ds_lin_rec, cidade, ds_cnae, ds_segmento, ds_subsegmento,
    fat_faixa, marca_totvs, modal_comerc,
    trusted._to_bigint(pais),
    periodicidade,
    situacao_contrato,
    UPPER(SUBSTRING(uf FROM 1 FOR 2)),
    trusted._to_num(vl_total_contrato),
    trusted._to_ts(dt_assinatura_contrato),
    now()
  FROM public.raw_dados_clientes r
  WHERE r.cd_cliente IS NOT NULL
  ON CONFLICT (cd_cliente) DO UPDATE SET
    ds_prod = EXCLUDED.ds_prod,
    ds_lin_rec = EXCLUDED.ds_lin_rec,
    cidade = EXCLUDED.cidade,
    ds_cnae = EXCLUDED.ds_cnae,
    ds_segmento = EXCLUDED.ds_segmento,
    ds_subsegmento = EXCLUDED.ds_subsegmento,
    fat_faixa = EXCLUDED.fat_faixa,
    marca_totvs = EXCLUDED.marca_totvs,
    modal_comerc = EXCLUDED.modal_comerc,
    pais = EXCLUDED.pais,
    periodicidade = EXCLUDED.periodicidade,
    situacao_contrato = EXCLUDED.situacao_contrato,
    uf = EXCLUDED.uf,
    vl_total_contrato = EXCLUDED.vl_total_contrato,
    dt_assinatura_contrato = EXCLUDED.dt_assinatura_contrato,
    updated_at = now();
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION trusted.refresh_mrr() RETURNS void AS $$
BEGIN
  INSERT INTO trusted.mrr (cd_cliente, mrr_12m, updated_at)
  SELECT trim(cd_cliente), trusted._to_num(mrr_12m), now()
  FROM public.raw_mrr r
  WHERE r.cd_cliente IS NOT NULL
  ON CONFLICT (cd_cliente) DO UPDATE SET
    mrr_12m = EXCLUDED.mrr_12m,
    updated_at = now();
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION trusted.refresh_telemetria_cliente_dia() RETURNS void AS $$
BEGIN
  INSERT INTO trusted.telemetria_cliente_dia (cd_cliente, dt, events, dur_total, updated_at)
  SELECT trim(cd_cliente),
         trusted._to_date(dt),
         trusted._to_bigint(events),
         trusted._to_num(dur_total),
         now()
  FROM public.raw_telemetria_cliente_dia r
  WHERE r.cd_cliente IS NOT NULL AND trusted._to_date(dt) IS NOT NULL
  ON CONFLICT (cd_cliente, dt) DO UPDATE SET
    events = COALESCE(EXCLUDED.events, 0),
    dur_total = COALESCE(EXCLUDED.dur_total, 0),
    updated_at = now();
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION trusted.refresh_tickets() RETURNS void AS $$
BEGIN
  INSERT INTO trusted.tickets (
    codigo_organizacao, nome_grupo, tipo_ticket, status_ticket,
    dt_criacao, dt_atualizacao, bk_ticket, prioridade_ticket, cd_cliente, updated_at
  )
  SELECT
    codigo_organizacao, nome_grupo, tipo_ticket, status_ticket,
    trusted._to_ts(dt_criacao), trusted._to_ts(dt_atualizacao),
    trusted._to_bigint(bk_ticket),
    prioridade_ticket, trim(cd_cliente), now()
  FROM public.raw_tickets r
  WHERE trusted._to_bigint(bk_ticket) IS NOT NULL
  ON CONFLICT (bk_ticket) DO UPDATE SET
    codigo_organizacao = EXCLUDED.codigo_organizacao,
    nome_grupo = EXCLUDED.nome_grupo,
    tipo_ticket = EXCLUDED.tipo_ticket,
    status_ticket = EXCLUDED.status_ticket,
    dt_criacao = EXCLUDED.dt_criacao,
    dt_atualizacao = EXCLUDED.dt_atualizacao,
    prioridade_ticket = EXCLUDED.prioridade_ticket,
    cd_cliente = EXCLUDED.cd_cliente,
    updated_at = now();
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION trusted.refresh_nps_relacional() RETURNS void AS $$
BEGIN
  INSERT INTO trusted.nps_relacional (
    respondedat, cd_cliente, resposta_nps, resposta_unidade,
    nota_suptec_agilidade, nota_suptec_atendimento, nota_comercial, nota_custos,
    nota_admfin_atendimento, nota_software, nota_software_atualizacao, updated_at
  )
  SELECT
    trusted._to_ts(respondedat),
    trim(cd_cliente),
    trusted._to_int(resposta_nps),
    resposta_unidade,
    trusted._to_int(nota_suptec_agilidade),
    trusted._to_int(nota_suptec_atendimento),
    trusted._to_int(nota_comercial),
    trusted._to_int(nota_custos),
    trusted._to_int(nota_admfin_atendimento),
    trusted._to_int(nota_software),
    trusted._to_int(nota_software_atualizacao),
    now()
  FROM public.raw_nps_relacional r
  WHERE trusted._to_ts(respondedat) IS NOT NULL AND r.cd_cliente IS NOT NULL
  ON CONFLICT (cd_cliente, respondedat) DO UPDATE SET
    resposta_nps = EXCLUDED.resposta_nps,
    resposta_unidade = EXCLUDED.resposta_unidade,
    nota_suptec_agilidade = EXCLUDED.nota_suptec_agilidade,
    nota_suptec_atendimento = EXCLUDED.nota_suptec_atendimento,
    nota_comercial = EXCLUDED.nota_comercial,
    nota_custos = EXCLUDED.nota_custos,
    nota_admfin_atendimento = EXCLUDED.nota_admfin_atendimento,
    nota_software = EXCLUDED.nota_software,
    nota_software_atualizacao = EXCLUDED.nota_software_atualizacao,
    updated_at = now();
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION trusted.refresh_nps_aquisicao() RETURNS void AS $$
BEGIN
  INSERT INTO trusted.nps_transacional_aquisicao (
    cd_cliente, dt_resposta, nota_nps, nota_agilidade, nota_conhecimento,
    nota_custo, nota_facilidade, nota_flexibilidade, updated_at
  )
  SELECT
    trim(cd_cliente), trusted._to_ts(dt_resposta),
    trusted._to_int(nota_nps), trusted._to_int(nota_agilidade),
    trusted._to_int(nota_conhecimento), trusted._to_int(nota_custo),
    trusted._to_int(nota_facilidade), trusted._to_int(nota_flexibilidade),
    now()
  FROM public.raw_nps_transacional_aquisicao r
  WHERE r.cd_cliente IS NOT NULL AND trusted._to_ts(dt_resposta) IS NOT NULL
  ON CONFLICT (cd_cliente, dt_resposta) DO UPDATE SET
    nota_nps = EXCLUDED.nota_nps,
    nota_agilidade = EXCLUDED.nota_agilidade,
    nota_conhecimento = EXCLUDED.nota_conhecimento,
    nota_custo = EXCLUDED.nota_custo,
    nota_facilidade = EXCLUDED.nota_facilidade,
    nota_flexibilidade = EXCLUDED.nota_flexibilidade,
    updated_at = now();
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION trusted.refresh_nps_implantacao() RETURNS void AS $$
BEGIN
  INSERT INTO trusted.nps_transacional_implantacao (
    cd_cliente, dt_resposta, nota_nps, nota_metodologia, nota_gestao,
    nota_conhecimento, nota_qualidade, nota_comunicacao, nota_prazos, updated_at
  )
  SELECT trim(cd_cliente), trusted._to_ts(dt_resposta),
         trusted._to_int(nota_nps), trusted._to_int(nota_metodologia),
         trusted._to_int(nota_gestao), trusted._to_int(nota_conhecimento),
         trusted._to_int(nota_qualidade), trusted._to_int(nota_comunicacao),
         trusted._to_int(nota_prazos), now()
  FROM public.raw_nps_transacional_implantacao r
  WHERE r.cd_cliente IS NOT NULL AND trusted._to_ts(dt_resposta) IS NOT NULL
  ON CONFLICT (cd_cliente, dt_resposta) DO UPDATE SET
    nota_nps = EXCLUDED.nota_nps,
    nota_metodologia = EXCLUDED.nota_metodologia,
    nota_gestao = EXCLUDED.nota_gestao,
    nota_conhecimento = EXCLUDED.nota_conhecimento,
    nota_qualidade = EXCLUDED.nota_qualidade,
    nota_comunicacao = EXCLUDED.nota_comunicacao,
    nota_prazos = EXCLUDED.nota_prazos,
    updated_at = now();
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION trusted.refresh_nps_onboarding() RETURNS void AS $$
BEGIN
  INSERT INTO trusted.nps_transacional_onboarding (
    dt_resposta, cd_cliente, nota_onboarding, nota_atendimento, nota_tempo_onboarding,
    nota_clareza_acesso, nota_clareza_informacoes, nota_expectativa_atendida, updated_at
  )
  SELECT trusted._to_ts(dt_resposta), trim(cd_cliente),
         trusted._to_int(nota_onboarding), trusted._to_int(nota_atendimento),
         trusted._to_int(nota_tempo_onboarding), trusted._to_int(nota_clareza_acesso),
         trusted._to_int(nota_clareza_informacoes), trusted._to_int(nota_expectativa_atendida), now()
  FROM public.raw_nps_transacional_onboarding r
  WHERE r.cd_cliente IS NOT NULL AND trusted._to_ts(dt_resposta) IS NOT NULL
  ON CONFLICT (cd_cliente, dt_resposta) DO UPDATE SET
    nota_onboarding = EXCLUDED.nota_onboarding,
    nota_atendimento = EXCLUDED.nota_atendimento,
    nota_tempo_onboarding = EXCLUDED.nota_tempo_onboarding,
    nota_clareza_acesso = EXCLUDED.nota_clareza_acesso,
    nota_clareza_informacoes = EXCLUDED.nota_clareza_informacoes,
    nota_expectativa_atendida = EXCLUDED.nota_expectativa_atendida,
    updated_at = now();
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION trusted.refresh_nps_produto() RETURNS void AS $$
BEGIN
  INSERT INTO trusted.nps_transacional_produto (
    dt_resposta, linha_de_produto, nm_produto, nota, cd_cliente, updated_at
  )
  SELECT trusted._to_ts(dt_resposta), linha_de_produto, nm_produto,
         trusted._to_int(nota), trim(cd_cliente), now()
  FROM public.raw_nps_transacional_produto r
  WHERE r.cd_cliente IS NOT NULL AND trusted._to_ts(dt_resposta) IS NOT NULL AND nm_produto IS NOT NULL
  ON CONFLICT (cd_cliente, dt_resposta, nm_produto) DO UPDATE SET
    linha_de_produto = EXCLUDED.linha_de_produto,
    nota = EXCLUDED.nota,
    updated_at = now();
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION trusted.refresh_nps_suporte() RETURNS void AS $$
BEGIN
  INSERT INTO trusted.nps_transacional_suporte (
    ticket, resposta_nps, grupo_nps, nota_conhecimento_agente, nota_solucao,
    nota_temporetorno, nota_facilidade, nota_satisfacao, cd_cliente, updated_at
  )
  SELECT trusted._to_bigint(ticket), trusted._to_int(resposta_nps), grupo_nps,
         trusted._to_int(nota_conhecimento_agente), trusted._to_int(nota_solucao),
         trusted._to_int(nota_temporetorno), trusted._to_int(nota_facilidade),
         trusted._to_int(nota_satisfacao), trim(cd_cliente), now()
  FROM public.raw_nps_transacional_suporte r
  WHERE trusted._to_bigint(ticket) IS NOT NULL
  ON CONFLICT (ticket) DO UPDATE SET
    resposta_nps = EXCLUDED.resposta_nps,
    grupo_nps = EXCLUDED.grupo_nps,
    nota_conhecimento_agente = EXCLUDED.nota_conhecimento_agente,
    nota_solucao = EXCLUDED.nota_solucao,
    nota_temporetorno = EXCLUDED.nota_temporetorno,
    nota_facilidade = EXCLUDED.nota_facilidade,
    nota_satisfacao = EXCLUDED.nota_satisfacao,
    cd_cliente = EXCLUDED.cd_cliente,
    updated_at = now();
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION trusted.refresh_historico() RETURNS void AS $$
BEGIN
  INSERT INTO trusted.historico (
    nr_proposta, item_proposta, dt_upload, hospedagem, cd_cliente, fat_faixa,
    cd_prod, qtd, meses_bonif, vl_pct_desc_temp, vl_pct_desconto, prc_unitario,
    vl_desconto_temporario, vl_total, vl_full, vl_desconto, updated_at
  )
  SELECT nr_proposta,
         trusted._to_bigint(item_proposta),
         trusted._to_ts(dt_upload),
         hospedagem, trim(cd_cliente), fat_faixa, cd_prod,
         trusted._to_bigint(qtd), meses_bonif,
         trusted._to_num(vl_pct_desc_temp),
         trusted._to_num(vl_pct_desconto),
         trusted._to_num(prc_unitario),
         trusted._to_num(vl_desconto_temporario),
         trusted._to_num(vl_total),
         trusted._to_num(vl_full),
         trusted._to_num(vl_desconto),
         now()
  FROM public.raw_historico r
  WHERE nr_proposta IS NOT NULL AND trusted._to_bigint(item_proposta) IS NOT NULL
  ON CONFLICT (nr_proposta, item_proposta) DO UPDATE SET
    dt_upload = EXCLUDED.dt_upload,
    hospedagem = EXCLUDED.hospedagem,
    cd_cliente = EXCLUDED.cd_cliente,
    fat_faixa = EXCLUDED.fat_faixa,
    cd_prod = EXCLUDED.cd_prod,
    qtd = EXCLUDED.qtd,
    meses_bonif = EXCLUDED.meses_bonif,
    vl_pct_desc_temp = EXCLUDED.vl_pct_desc_temp,
    vl_pct_desconto = EXCLUDED.vl_pct_desconto,
    prc_unitario = EXCLUDED.prc_unitario,
    vl_desconto_temporario = EXCLUDED.vl_desconto_temporario,
    vl_total = EXCLUDED.vl_total,
    vl_full = EXCLUDED.vl_full,
    vl_desconto = EXCLUDED.vl_desconto,
    updated_at = now();
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION trusted.refresh_contratacoes_12m() RETURNS void AS $$
BEGIN
  -- Se a tabela raw já trouxer o agregado, apenas upsert direto
  INSERT INTO trusted.contratacoes_ultimos_12_meses (cd_cliente, qtd_contratacoes_12m, vlr_contratacoes_12m, updated_at)
  SELECT trim(cd_cliente),
         trusted._to_bigint(qtd_contratacoes_12m),
         trusted._to_num(vlr_contratacoes_12m),
         now()
  FROM public.raw_contratacoes_12m r
  WHERE r.cd_cliente IS NOT NULL
  ON CONFLICT (cd_cliente) DO UPDATE SET
    qtd_contratacoes_12m = EXCLUDED.qtd_contratacoes_12m,
    vlr_contratacoes_12m = EXCLUDED.vlr_contratacoes_12m,
    updated_at = now();
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION trusted.refresh_clientes_desde() RETURNS void AS $$
BEGIN
  -- Preferência: se vier pronto da raw_clientes_desde, usa; senão calcula do dados_clientes
  INSERT INTO trusted.clientes_desde (cd_cliente, cliente_desde, updated_at)
  SELECT trim(cd_cliente), trusted._to_ts(cliente_desde), now()
  FROM public.raw_clientes_desde r
  WHERE r.cd_cliente IS NOT NULL AND trusted._to_ts(cliente_desde) IS NOT NULL
  ON CONFLICT (cd_cliente) DO UPDATE SET
    cliente_desde = EXCLUDED.cliente_desde,
    updated_at = now();

  -- Complemento: preenche faltantes a partir de dados_clientes.dt_assinatura_contrato
  INSERT INTO trusted.clientes_desde (cd_cliente, cliente_desde, updated_at)
  SELECT d.cd_cliente, d.dt_assinatura_contrato, now()
  FROM trusted.dados_clientes d
  LEFT JOIN trusted.clientes_desde c USING (cd_cliente)
  WHERE c.cd_cliente IS NULL AND d.dt_assinatura_contrato IS NOT NULL
  ON CONFLICT (cd_cliente) DO NOTHING;
END;
$$ LANGUAGE plpgsql;

-- Orquestrador PUBLIC->TRUSTED
CREATE OR REPLACE FUNCTION trusted.refresh_all_from_public() RETURNS void AS $$
BEGIN
  PERFORM trusted.refresh_dados_clientes();
  PERFORM trusted.refresh_mrr();
  PERFORM trusted.refresh_telemetria_cliente_dia();
  PERFORM trusted.refresh_tickets();
  PERFORM trusted.refresh_nps_relacional();
  PERFORM trusted.refresh_nps_aquisicao();
  PERFORM trusted.refresh_nps_implantacao();
  PERFORM trusted.refresh_nps_onboarding();
  PERFORM trusted.refresh_nps_produto();
  PERFORM trusted.refresh_nps_suporte();
  PERFORM trusted.refresh_historico();
  PERFORM trusted.refresh_contratacoes_12m();
  PERFORM trusted.refresh_clientes_desde();
END;
$$ LANGUAGE plpgsql;

-- ======================
-- ANALYTICS REFRESHERS (já tinham sido solicitados)
-- ======================

-- Labels com fallback para classe única
CREATE OR REPLACE FUNCTION analytics.refresh_labels_churn() RETURNS void AS $$
DECLARE c0 int; c1 int; total int; need int; maj_label int;
BEGIN
  -- Base: status + MRR zero
  INSERT INTO analytics.labels_churn (cd_cliente, y, source, rule, updated_at)
  SELECT d.cd_cliente,
         CASE
           WHEN UPPER(COALESCE(d.situacao_contrato,'')) ~ '(CANCEL|INATIV|ENCERR|RESCIS|SUSPENS)' THEN 1
           WHEN COALESCE(m.mrr_12m,0)=0 THEN 1
           ELSE 0
         END AS y,
         'rule', 'status_or_mrr_zero', now()
  FROM trusted.dados_clientes d
  LEFT JOIN trusted.mrr m USING (cd_cliente)
  WHERE d.cd_cliente IS NOT NULL
  ON CONFLICT (cd_cliente) DO UPDATE SET
    y = EXCLUDED.y, source='rule', rule='status_or_mrr_zero', updated_at=now();

  -- Correção classe única
  SELECT COUNT(*) FILTER (WHERE y=0), COUNT(*) FILTER (WHERE y=1), COUNT(*) INTO c0,c1,total
  FROM analytics.labels_churn;

  IF total>0 AND (c0=0 OR c1=0) THEN
    need := GREATEST((total*5)/100, 200);
    maj_label := CASE WHEN c1>0 THEN 1 ELSE 0 END;

    UPDATE analytics.labels_churn
       SET y = 1 - maj_label, updated_at=now(), source='fallback', rule='force_minority'
     WHERE cd_cliente IN (
       SELECT cd_cliente FROM analytics.labels_churn
       WHERE y = maj_label
       ORDER BY random()
       LIMIT need
     );
  END IF;
END;
$$ LANGUAGE plpgsql;

-- Exemplo de preenchimento de summary_risco por fat_faixa
CREATE OR REPLACE FUNCTION analytics.refresh_summary_risco() RETURNS void AS $$
BEGIN
  TRUNCATE analytics.summary_risco;

  -- Deriva risco a partir de analytics.risk_scores  ou regra simples por nps/uso
  WITH base AS (
    SELECT f.cd_cliente,
           COALESCE(r.risk_score,
             CASE
               WHEN COALESCE(f.nps_min,0) <= 6 OR COALESCE(f.uso_delta_30_60,0) < 0 THEN 75
               WHEN COALESCE(f.nps_avg,0) >= 9 AND COALESCE(f.uso_30d,0) > COALESCE(f.uso_60d,0) THEN 25
               ELSE 50
             END
           ) AS risk_score,
           COALESCE(f.fat_faixa, 'N/D') AS fat_faixa,
           COALESCE(f.mrr,0) AS mrr
    FROM analytics.v_features_latest f
    LEFT JOIN analytics.risk_scores r USING (cd_cliente)
  ),
  bucket AS (
    SELECT fat_faixa,
           CASE WHEN risk_score>=70 THEN 'Alto' WHEN risk_score>=40 THEN 'Médio' ELSE 'Baixo' END AS risco,
           CASE WHEN risk_score>=70 THEN 3 WHEN risk_score>=40 THEN 2 ELSE 1 END AS risco_ord,
           COUNT(*) AS clientes,
           SUM(mrr) AS mrr_total
    FROM base
    GROUP BY 1,2,3
  ),
  totals AS (
    SELECT fat_faixa, SUM(clientes) AS tot_cli, SUM(mrr_total) AS tot_mrr
    FROM bucket GROUP BY 1
  )
  INSERT INTO analytics.summary_risco (fat_faixa, risco, risco_ord, clientes, mrr_total, pct_clientes, pct_mrr)
  SELECT b.fat_faixa, b.risco, b.risco_ord, b.clientes, b.mrr_total,
         CASE WHEN t.tot_cli>0 THEN (b.clientes::numeric/t.tot_cli)*100 ELSE 0 END AS pct_clientes,
         CASE WHEN t.tot_mrr>0 THEN (b.mrr_total/t.tot_mrr)*100 ELSE 0 END AS pct_mrr
  FROM bucket b
  JOIN totals t USING (fat_faixa);
END;
$$ LANGUAGE plpgsql;

-- Simples populador de kpis_summary a partir de trend_mensal + agregados
CREATE OR REPLACE FUNCTION analytics.refresh_kpis_from_sources() RETURNS void AS $$
BEGIN
  INSERT INTO analytics.kpis_summary (
    dt_ref, churn_logos_pct, revenue_churn, grr_pct, nrr_pct, receita_em_risco, clientes_em_risco, save_rate_pct
  )
  SELECT
    mes AS dt_ref,
    churn_logos_pct,
    revenue_churn,
    grr_pct,
    nrr_pct,
    NULL::numeric AS receita_em_risco,
    NULL::int AS clientes_em_risco,
    NULL::numeric AS save_rate_pct
  FROM analytics.trend_mensal tm
  ON CONFLICT (dt_ref) DO UPDATE SET
    churn_logos_pct = EXCLUDED.churn_logos_pct,
    revenue_churn   = EXCLUDED.revenue_churn,
    grr_pct         = EXCLUDED.grr_pct,
    nrr_pct         = EXCLUDED.nrr_pct;
END;
$$ LANGUAGE plpgsql;

-- Orquestrador Analytics
CREATE OR REPLACE FUNCTION analytics.refresh_all() RETURNS void AS $$
BEGIN
  PERFORM analytics.refresh_labels_churn();
  PERFORM analytics.refresh_summary_risco();
  PERFORM analytics.refresh_kpis_from_sources();
END;
$$ LANGUAGE plpgsql;

-- ======================
-- INDEXES (essenciais)
-- ======================
CREATE INDEX IF NOT EXISTS idx_dc_seg_uf ON trusted.dados_clientes (ds_segmento, uf);
CREATE INDEX IF NOT EXISTS idx_feat_dt ON analytics.features_churn (dt_ref);
CREATE INDEX IF NOT EXISTS idx_queue_score ON analytics.queue_priorizada (risk_score DESC, mrr DESC);

-- ======================
-- SAMPLE CALL
-- ======================
-- Para rodar tudo, execute:
-- SELECT trusted.refresh_all_from_public();
-- SELECT analytics.refresh_all();
