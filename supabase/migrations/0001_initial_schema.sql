-- DEALIQ — initial schema (Phase 1)
-- Target: Supabase Postgres 15+ (also runs on vanilla Postgres 16 with pgvector).
-- Principles: provenance on every financial value; point-in-time queries;
-- append-only audit trail for assumptions.

create extension if not exists vector;
create extension if not exists pgcrypto;  -- gen_random_uuid()

-- ---------------------------------------------------------------------------
-- Enumerations
-- ---------------------------------------------------------------------------
create type provenance_class as enum ('VERIFIED', 'REPORTED', 'CALCULATED', 'ESTIMATED', 'AI_GENERATED');
create type verification_status as enum ('analyst_confirmed', 'auto_extracted', 'unverified');
create type reporting_basis as enum ('consolidated', 'standalone', 'transaction', 'not_stated', 'not_applicable');
create type company_type as enum ('listed', 'private');
create type agent_status as enum ('queued', 'running', 'succeeded', 'failed', 'awaiting_review', 'cancelled');

-- ---------------------------------------------------------------------------
-- Reference entities
-- ---------------------------------------------------------------------------
create table companies (
    id              text primary key,                       -- stable slug, e.g. 'tcpl'
    legal_name      text not null,
    short_name      text not null,
    company_type    company_type not null,
    country         char(2) not null,
    sector          text,
    nse_symbol      text,
    bse_code        text,
    cin             text,                                   -- India MCA
    sec_cik         text,                                   -- SEC EDGAR
    brands          text[] not null default '{}',
    created_at      timestamptz not null default now(),
    updated_at      timestamptz not null default now()
);

create table sources (
    id              text primary key,
    title           text not null,
    publisher       text not null,
    url             text not null check (url ~ '^https?://'),
    tier            smallint not null check (tier between 1 and 4),  -- 1 regulatory … 4 secondary
    published_on    date not null,
    retrieved_on    date not null,
    notes           text,
    created_at      timestamptz not null default now(),
    check (retrieved_on >= published_on)
);

-- ---------------------------------------------------------------------------
-- Financial observations: one row per (company, metric, period, basis, source)
-- ---------------------------------------------------------------------------
create table financial_observations (
    id              text primary key,
    company_id      text not null references companies(id),
    metric          text not null,
    label           text not null,
    value           numeric not null,
    currency        char(3),                                -- null for ratios / %
    unit            text not null,                          -- crore | million | percent | ratio | shares | x
    period          text not null,                          -- 'FY2022-23', or ISO date for events
    period_end      date,
    basis           reporting_basis not null,
    provenance      provenance_class not null,
    source_id       text not null references sources(id),
    source_page     integer check (source_page > 0),
    published_on    date not null,                          -- drives point-in-time filtering
    retrieved_on    date not null default current_date,
    verification    verification_status not null default 'unverified',
    note            text,
    created_at      timestamptz not null default now(),
    unique (company_id, metric, period, basis, source_id),
    -- CALCULATED / ESTIMATED / AI_GENERATED values live in calculation tables, not here.
    check (provenance in ('VERIFIED', 'REPORTED'))
);
create index financial_observations_company_metric on financial_observations (company_id, metric, period_end);
create index financial_observations_published on financial_observations (published_on);

-- VERIFIED requires an official (tier 1–2) source; enforced by trigger because it spans tables.
create function enforce_verified_source_tier() returns trigger language plpgsql as $$
declare src_tier smallint; src_published date;
begin
    select tier, published_on into src_tier, src_published from sources where id = new.source_id;
    if new.provenance = 'VERIFIED' and src_tier > 2 then
        raise exception 'Observation % marked VERIFIED but source % is tier %', new.id, new.source_id, src_tier;
    end if;
    if new.published_on < src_published then
        raise exception 'Observation % published before its source', new.id;
    end if;
    return new;
end $$;
create trigger financial_observations_verified_tier
    before insert or update on financial_observations
    for each row execute function enforce_verified_source_tier();

-- ---------------------------------------------------------------------------
-- Deals
-- ---------------------------------------------------------------------------
create table deals (
    id              text primary key,
    name            text not null,
    acquirer_id     text not null references companies(id),
    target_id       text not null references companies(id),
    status          text not null,
    announced_on    date not null,
    summary         text,
    created_at      timestamptz not null default now(),
    check (acquirer_id <> target_id)
);

create table deal_events (
    id              text primary key,
    deal_id         text not null references deals(id) on delete cascade,
    event_date      date not null,
    event_type      text not null check (event_type in ('announcement', 'completion', 'tranche', 'update')),
    title           text not null,
    detail          text not null,
    source_id       text not null references sources(id)
);
create index deal_events_deal on deal_events (deal_id, event_date);

-- Point-in-time view: only what was public on or before :as_of.
create function financial_observations_as_of(p_deal_id text, p_as_of date)
returns setof financial_observations language sql stable as $$
    select o.*
    from financial_observations o
    join deals d on o.company_id in (d.acquirer_id, d.target_id)
    join sources s on s.id = o.source_id
    where d.id = p_deal_id
      and o.published_on <= p_as_of
      and s.published_on <= p_as_of
$$;

-- ---------------------------------------------------------------------------
-- Assumptions + append-only audit trail
-- ---------------------------------------------------------------------------
create table assumptions (
    id              uuid primary key default gen_random_uuid(),
    deal_id         text not null references deals(id) on delete cascade,
    scenario        text not null default 'base' check (scenario in ('bear', 'base', 'bull', 'custom')),
    module          text not null,                          -- valuation | synergies | structuring | ...
    key             text not null,                          -- e.g. 'wacc', 'terminal_growth'
    value           numeric not null,
    unit            text not null,
    rationale       text,
    source_id       text references sources(id),            -- optional supporting evidence
    archived        boolean not null default false,         -- assumptions with history are archived, never deleted
    updated_by      uuid,                                   -- auth.users.id on Supabase
    updated_at      timestamptz not null default now(),
    unique (deal_id, scenario, module, key)
);

create table assumption_changes (
    id              bigint generated always as identity primary key,
    assumption_id   uuid not null references assumptions(id) on delete restrict,  -- audit history blocks hard deletes; archive instead
    old_value       numeric,
    new_value       numeric not null,
    changed_by      uuid,
    changed_at      timestamptz not null default now(),
    reason          text
);

create function log_assumption_change() returns trigger language plpgsql as $$
begin
    if tg_op = 'INSERT' then
        insert into assumption_changes (assumption_id, old_value, new_value, changed_by)
        values (new.id, null, new.value, new.updated_by);
    elsif new.value is distinct from old.value then
        insert into assumption_changes (assumption_id, old_value, new_value, changed_by)
        values (new.id, old.value, new.value, new.updated_by);
    end if;
    return new;
end $$;
create trigger assumptions_audit after insert or update on assumptions
    for each row execute function log_assumption_change();

-- Audit rows are immutable.
create function forbid_mutation() returns trigger language plpgsql as $$
begin raise exception 'assumption_changes is append-only'; end $$;
create trigger assumption_changes_immutable before update or delete on assumption_changes
    for each row execute function forbid_mutation();

-- ---------------------------------------------------------------------------
-- Calculated outputs (deterministic engine results, cached with lineage)
-- ---------------------------------------------------------------------------
create table calculated_metrics (
    id              uuid primary key default gen_random_uuid(),
    deal_id         text references deals(id) on delete cascade,
    company_id      text references companies(id),
    metric          text not null,
    value           numeric not null,
    unit            text not null,
    provenance      provenance_class not null check (provenance in ('CALCULATED', 'ESTIMATED')),
    formula         text not null,
    input_observation_ids text[] not null default '{}',
    input_assumption_ids  uuid[] not null default '{}',
    engine_version  text not null,
    as_of           date not null,
    computed_at     timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- Documents + RAG chunks
-- ---------------------------------------------------------------------------
create table documents (
    id              uuid primary key default gen_random_uuid(),
    company_id      text references companies(id),
    deal_id         text references deals(id),
    source_id       text references sources(id),
    file_name       text not null,
    storage_path    text not null,                          -- private Supabase Storage bucket
    mime_type       text not null check (mime_type = 'application/pdf'),
    sha256          char(64) not null unique,
    page_count      integer,
    uploaded_by     uuid,
    uploaded_at     timestamptz not null default now(),
    parse_status    text not null default 'pending' check (parse_status in ('pending', 'parsed', 'failed'))
);

create table document_chunks (
    id              bigint generated always as identity primary key,
    document_id     uuid not null references documents(id) on delete cascade,
    page_number     integer not null check (page_number > 0),
    chunk_index     integer not null,
    content         text not null,
    embedding       vector(768),                             -- Gemini text-embedding-004; change via new migration if the embedding model changes
    unique (document_id, page_number, chunk_index)
);
create index document_chunks_embedding on document_chunks using hnsw (embedding vector_cosine_ops);

-- ---------------------------------------------------------------------------
-- Agent orchestration log
-- ---------------------------------------------------------------------------
create table agent_runs (
    id              uuid primary key default gen_random_uuid(),
    deal_id         text references deals(id) on delete cascade,
    graph_run_id    uuid not null,
    agent           text not null,
    status          agent_status not null default 'queued',
    attempt         smallint not null default 1,
    input           jsonb not null default '{}',
    output          jsonb,
    error           text,
    confidence      numeric check (confidence between 0 and 1),
    needs_human_review boolean not null default false,
    started_at      timestamptz,
    finished_at     timestamptz
);
create index agent_runs_graph on agent_runs (graph_run_id, agent);

-- ---------------------------------------------------------------------------
-- Security: RLS on by default. The FastAPI backend connects with the service
-- role (bypasses RLS). Policies for authenticated users arrive with auth in Phase 2.
-- ---------------------------------------------------------------------------
alter table companies               enable row level security;
alter table sources                 enable row level security;
alter table financial_observations  enable row level security;
alter table deals                   enable row level security;
alter table deal_events             enable row level security;
alter table assumptions             enable row level security;
alter table assumption_changes      enable row level security;
alter table calculated_metrics      enable row level security;
alter table documents               enable row level security;
alter table document_chunks         enable row level security;
alter table agent_runs              enable row level security;
