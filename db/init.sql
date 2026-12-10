-- Enable pgvector extension for dense retrieval
CREATE EXTENSION IF NOT EXISTS vector;

-- NCERT chunks for hybrid RAG (Track A & Track C)
CREATE TABLE IF NOT EXISTS ncert_chunks (
    chunk_id SERIAL PRIMARY KEY,
    subject TEXT NOT NULL CHECK (subject IN ('biology', 'chemistry', 'physics')),
    class_level SMALLINT NOT NULL CHECK (class_level IN (11, 12)),
    chapter_code TEXT NOT NULL,
    chapter_title TEXT NOT NULL,
    section_title TEXT,
    page_number INTEGER NOT NULL,
    content TEXT NOT NULL,
    content_tsv TSVECTOR GENERATED ALWAYS AS (
        setweight(to_tsvector('english', coalesce(chapter_title, '') || ' ' || coalesce(section_title, '')), 'A') ||
        setweight(to_tsvector('english', content), 'B')
    ) STORED,
    embedding VECTOR(768),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ncert_chunks_tsv ON ncert_chunks USING GIN (content_tsv);
CREATE INDEX IF NOT EXISTS idx_ncert_chunks_subject_chapter ON ncert_chunks (subject, chapter_code);

-- RAG additions (same as db/migrations/001_rag.sql)
ALTER TABLE ncert_chunks ADD COLUMN IF NOT EXISTS embedding_model TEXT;
ALTER TABLE ncert_chunks ADD COLUMN IF NOT EXISTS chunk_index INTEGER;
CREATE INDEX IF NOT EXISTS idx_ncert_chunks_embedding ON ncert_chunks USING hnsw (embedding vector_cosine_ops);

-- General question bank (Track A/C generated/verified & Track B template-computed)
CREATE TABLE IF NOT EXISTS questions (
    question_id SERIAL PRIMARY KEY,
    stem TEXT NOT NULL,
    options JSONB NOT NULL,
    correct_option TEXT NOT NULL CHECK (correct_option IN ('A', 'B', 'C', 'D')),
    explanation TEXT,
    subject TEXT NOT NULL CHECK (subject IN ('biology', 'chemistry', 'physics')),
    chapter TEXT NOT NULL,
    topic TEXT,
    format TEXT NOT NULL DEFAULT 'mcq',
    difficulty TEXT NOT NULL DEFAULT 'standard',
    track TEXT NOT NULL CHECK (track IN ('A', 'B', 'C')),
    source TEXT NOT NULL CHECK (source IN ('generated', 'template')),
    trust_level TEXT NOT NULL CHECK (trust_level IN ('computed', 'verified', 'unverified')),
    ncert_reference JSONB,
    template_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Real NEET UG Past-Year Questions (Gold trust level; source of truth for mocks)
CREATE TABLE IF NOT EXISTS pyqs (
    question_id SERIAL PRIMARY KEY,
    year SMALLINT NOT NULL,
    paper TEXT NOT NULL DEFAULT 'main',
    question_number SMALLINT NOT NULL,
    section TEXT,
    subject TEXT NOT NULL CHECK (subject IN ('biology', 'chemistry', 'physics')),
    chapter TEXT,
    topic TEXT,
    format TEXT NOT NULL DEFAULT 'mcq',
    difficulty TEXT,
    stem TEXT NOT NULL,
    options JSONB NOT NULL,
    media JSONB, -- e.g. {"stem": "...", "options": {"A": "...", ...}}
    official_answer TEXT NOT NULL CHECK (official_answer IN ('A', 'B', 'C', 'D', 'BONUS', 'DROPPED')),
    key_status TEXT NOT NULL DEFAULT 'official' CHECK (key_status IN ('official', 'disputed', 'dropped')),
    tag_status TEXT NOT NULL DEFAULT 'unreviewed' CHECK (tag_status IN ('unreviewed', 'llm_proposed', 'reviewed')),
    in_current_syllabus BOOLEAN NOT NULL DEFAULT TRUE,
    explanation TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (year, paper, question_number)
);

-- Mock exams (supports both 180-compulsory and 200-question Section A/B patterns)
CREATE TABLE IF NOT EXISTS mock_exams (
    mock_id SERIAL PRIMARY KEY,
    mock_type TEXT NOT NULL CHECK (mock_type IN ('replay', 'composed')),
    source_year SMALLINT,
    pattern_config JSONB NOT NULL,
    start_time TIMESTAMPTZ,
    end_time TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'not_started' CHECK (status IN ('not_started', 'in_progress', 'submitted', 'auto_submitted')),
    total_score INTEGER,
    per_subject_scores JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- PYQ-Only Mock Invariant enforced at the DB level via FK directly to pyqs(question_id)
CREATE TABLE IF NOT EXISTS mock_questions (
    mock_id INTEGER NOT NULL REFERENCES mock_exams(mock_id) ON DELETE CASCADE,
    question_id INTEGER NOT NULL REFERENCES pyqs(question_id) ON DELETE RESTRICT,
    position SMALLINT NOT NULL,
    subject TEXT NOT NULL CHECK (subject IN ('biology', 'chemistry', 'physics')),
    section TEXT,
    marked_for_review BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (mock_id, position),
    UNIQUE (mock_id, question_id)
);
