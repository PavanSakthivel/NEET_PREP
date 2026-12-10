-- RAG additions to ncert_chunks. Safe to run more than once.
-- scripts/ingest_ncert.py applies this automatically before ingesting.

-- Which embedding model produced each vector (vectors from different models must not be mixed)
ALTER TABLE ncert_chunks ADD COLUMN IF NOT EXISTS embedding_model TEXT;

-- Order of the chunk within its chapter (useful for showing neighbouring context)
ALTER TABLE ncert_chunks ADD COLUMN IF NOT EXISTS chunk_index INTEGER;

-- Approximate nearest-neighbour index for cosine similarity
CREATE INDEX IF NOT EXISTS idx_ncert_chunks_embedding
    ON ncert_chunks USING hnsw (embedding vector_cosine_ops);
