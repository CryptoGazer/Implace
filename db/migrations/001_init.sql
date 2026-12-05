-- 001: knowledge-base schema (PLAN section 3). Public knowledge only: no patient data is ever stored.
-- Applied by `make migrate` (services/api/app/db/migrate.py) inside one transaction.

-- Extensions live in public so that tests running in a throwaway schema never drop them.
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;

-- What we track and how much we trust it (authority_rank 1 = highest, see PLAN 5A).
CREATE TABLE sources (
    id              text PRIMARY KEY,               -- 'D01', 'T01:NE', 'WHO:rsv'
    title           text NOT NULL,
    publisher       text,
    kind            text NOT NULL CHECK (kind IN ('federal_guideline', 'federal_law', 'cantonal',
                        'association', 'product_info', 'patient_info', 'international_signal')),
    authority_rank  int  NOT NULL DEFAULT 5,
    url             text,
    lang            text,
    canton          char(2),
    version_label   text,                           -- as published, e.g. 'Stand Februar 2026'
    check_every     interval,
    last_checked_at timestamptz,
    last_hash       text
);

-- Every version of a document; old versions are kept for as_of queries and rollback.
CREATE TABLE document_versions (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id      text NOT NULL REFERENCES sources (id),
    version_label  text NOT NULL,                   -- as printed, e.g. 'Stand Februar 2026'
    published_date date,
    valid_from     date,
    valid_to       date,                            -- NULL = still valid
    content_hash   text NOT NULL,
    file_uri       text,
    status         text NOT NULL DEFAULT 'draft'
                   CHECK (status IN ('draft', 'in_review', 'published', 'retired')),
    approved_by    text,
    approved_at    timestamptz,
    UNIQUE (source_id, content_hash)
);

-- Passages for RAG and for citations. The full-text config follows the chunk language.
CREATE TABLE chunks (
    id           text PRIMARY KEY,                  -- doc:page:section, e.g. 'D01:p43:L'
    version_id   bigint NOT NULL REFERENCES document_versions (id) ON DELETE CASCADE,
    page_from    int,
    page_to      int,
    section_path text,
    lang         text NOT NULL DEFAULT 'de' CHECK (lang IN ('de', 'fr', 'it', 'rm', 'en')),
    vaccines     text[] NOT NULL DEFAULT '{}',
    text         text NOT NULL,
    tsv          tsvector GENERATED ALWAYS AS (
                     to_tsvector(
                         CASE lang
                             WHEN 'de' THEN 'german'::regconfig
                             WHEN 'fr' THEN 'french'::regconfig
                             WHEN 'it' THEN 'italian'::regconfig
                             WHEN 'en' THEN 'english'::regconfig
                             ELSE 'simple'::regconfig
                         END,
                         text)
                 ) STORED,
    -- Qwen/Qwen3-Embedding-8B requested with dimensions=1024 (EMBED_DIM). HNSW supports up to 2000.
    embedding    vector(1024)
);
CREATE INDEX chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX chunks_tsv_gin ON chunks USING gin (tsv);
CREATE INDEX chunks_version ON chunks (version_id);
CREATE INDEX chunks_vaccines_gin ON chunks USING gin (vaccines);

-- Cantonal pharmacy rules from 02_Cantonal_table.xlsx. `data` holds the full CantonRule
-- (services/api/contracts/cantons.py); the key columns are for lookups and the update-center diff.
CREATE TABLE cantonal_rules (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    canton     char(2) NOT NULL,
    vaccine    text NOT NULL,
    permission text NOT NULL,
    data       jsonb NOT NULL,
    version_id bigint NOT NULL REFERENCES document_versions (id) ON DELETE CASCADE,
    valid_from date,
    valid_to   date,
    UNIQUE (version_id, canton, vaccine)
);
CREATE INDEX cantonal_rules_lookup ON cantonal_rules (canton, vaccine);

-- Brands, abbreviations and insurance terms in 5 languages -> codes (booklet normalization).
CREATE TABLE glossary (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    term       text NOT NULL,
    lang       text,
    kind       text NOT NULL,                       -- brand | abbreviation | insurance_term | section
    maps_to    text[] NOT NULL,                     -- e.g. Twinrix -> {hepa, hepb}
    version_id bigint REFERENCES document_versions (id) ON DELETE CASCADE
);
CREATE INDEX glossary_term_trgm ON glossary USING gin (lower(term) gin_trgm_ops);

-- Rule <-> verbatim quote, checked in CI against chunks.text.
CREATE TABLE rule_bindings (
    rule_id       text NOT NULL,
    rules_git_sha text NOT NULL,
    chunk_id      text NOT NULL REFERENCES chunks (id),
    quote         text NOT NULL,
    PRIMARY KEY (rule_id, rules_git_sha, chunk_id)
);

-- Update center (PLAN 5A): one row per detected or uploaded change.
CREATE TABLE change_requests (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id      text NOT NULL REFERENCES sources (id),
    old_version_id bigint REFERENCES document_versions (id),
    new_version_id bigint NOT NULL REFERENCES document_versions (id),
    summary        text,
    diff           jsonb,
    impact         jsonb,                           -- { rule_ids: [], tests: [] }
    status         text NOT NULL DEFAULT 'open'
                   CHECK (status IN ('open', 'approved', 'rejected')),
    reviewer       text,
    created_at     timestamptz NOT NULL DEFAULT now(),
    decided_at     timestamptz
);

-- Published knowledge snapshots; every answer carries snapshot_id. Exactly one is active.
CREATE TABLE knowledge_snapshots (
    id            text PRIMARY KEY,                 -- e.g. 'snap-0001'
    created_at    timestamptz NOT NULL DEFAULT now(),
    rules_git_sha text,
    version_ids   bigint[] NOT NULL DEFAULT '{}',
    active        boolean NOT NULL DEFAULT false,
    note          text
);
CREATE UNIQUE INDEX knowledge_snapshots_one_active ON knowledge_snapshots (active) WHERE active;

-- Which snapshot and rules produced an answer. NO personal data: no profile, no question text.
CREATE TABLE answer_audit (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ts          timestamptz NOT NULL DEFAULT now(),
    snapshot_id text NOT NULL,
    rule_ids    text[] NOT NULL DEFAULT '{}',
    kind        text NOT NULL                       -- assess | rules | rag | unknown
);
