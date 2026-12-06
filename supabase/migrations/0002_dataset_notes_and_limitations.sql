-- DEALIQ — Phase 2 schema addition.
-- Carries the two narrative, non-numeric tables the seed-store JSON files
-- already produce (deal.limitations, and whole-dataset scope notes like the
-- screening universe's disclaimer) so the Postgres-backed repository can
-- match the seed store's capabilities exactly, rather than silently
-- dropping this part of the provenance story once a deal runs on a real
-- database instead of the version-controlled seed files.

create table deal_limitations (
    id              bigint generated always as identity primary key,
    deal_id         text not null references deals(id) on delete cascade,
    note            text not null,
    created_at      timestamptz not null default now()
);
create index deal_limitations_deal on deal_limitations (deal_id);

-- Not every note is about one deal — e.g. the Deal Origination screening
-- universe's scope disclaimer applies to a whole dataset, not a deal.
create table dataset_notes (
    id              bigint generated always as identity primary key,
    dataset         text not null,                         -- matches the seed file's stem, e.g. 'screening_universe_fmcg_snacks'
    note            text not null,
    created_at      timestamptz not null default now()
);
create index dataset_notes_dataset on dataset_notes (dataset);
