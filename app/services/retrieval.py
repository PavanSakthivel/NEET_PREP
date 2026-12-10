"""Hybrid retrieval over ncert_chunks: dense (pgvector) + IDF-weighted keyword (tsvector),
merged with Reciprocal Rank Fusion (RRF).

This is the single implementation of "search the textbook". The CLI
(scripts/search_ncert.py), the evaluation (scripts/eval_retrieval.py) and later
the API all call it, so a number measured by the evaluation is the number the
app gets.
"""
from __future__ import annotations

from psycopg.rows import dict_row

from app.config import settings
from app.services.embeddings import embed_query, to_pgvector

RRF_K = 60  # standard RRF constant: score = sum(1 / (RRF_K + rank))

# Soft subject preference shared by Track A and retrieval evaluation. Fused RRF scores
# are ~0.014-0.033, so 0.004 lets a same-subject chunk overtake a few ranks of other-subject
# chunks without hiding a clearly better cross-subject hit.
SUBJECT_BOOST = 0.004
POOL_MULTIPLIER = 3  # candidates fetched per wanted passage when soft-boosting

# Sparse side extracts unique English-stemmed lexemes from the query, computes
# BM25-style IDF for each lexeme against the (optionally subject-filtered) corpus,
# and sums idf * normalized ts_rank per chunk. This keeps rare domain terms (e.g.
# "bulliform") from being drowned out by common words ("cell", "function"), and
# degrades cleanly to 0 sparse rows when a query contains only stop words.
HYBRID_SQL = """
WITH q_terms AS (
    SELECT DISTINCT
        to_tsquery(
            'simple',
            '''' || replace(replace(lex, '\\', ''), '''', '') || ''''
        ) AS term_tsq
    FROM unnest(tsvector_to_array(to_tsvector('english', %(qtext)s))) AS lex
    WHERE replace(replace(lex, '\\', ''), '''', '') <> ''
),
corpus AS (
    SELECT GREATEST(COUNT(*), 1)::float AS total_docs
    FROM ncert_chunks
    WHERE (%(subj)s::text IS NULL OR subject = %(subj)s)
),
term_idf AS (
    SELECT
        t.term_tsq,
        LN(
            1.0 + (
                (SELECT total_docs FROM corpus) - df.cnt + 0.5
            ) / (df.cnt + 0.5)
        ) AS idf
    FROM q_terms t
    CROSS JOIN LATERAL (
        SELECT COUNT(*)::float AS cnt
        FROM ncert_chunks
        WHERE content_tsv @@ t.term_tsq
          AND (%(subj)s::text IS NULL OR subject = %(subj)s)
    ) df
    WHERE df.cnt > 0
),
dense AS (
    SELECT chunk_id, ROW_NUMBER() OVER (ORDER BY embedding <=> %(qvec)s::vector) AS r
    FROM ncert_chunks
    WHERE embedding IS NOT NULL
      AND (embedding_model IS NULL OR embedding_model = %(model)s)
      AND (%(subj)s::text IS NULL OR subject = %(subj)s)
    ORDER BY embedding <=> %(qvec)s::vector
    LIMIT %(pool)s
),
sparse_scores AS (
    SELECT
        c.chunk_id,
        SUM(t.idf * ts_rank(c.content_tsv, t.term_tsq, 32)) AS s_score
    FROM term_idf t
    JOIN ncert_chunks c
      ON c.content_tsv @@ t.term_tsq
     AND (%(subj)s::text IS NULL OR c.subject = %(subj)s)
    GROUP BY c.chunk_id
),
sparse AS (
    SELECT chunk_id, ROW_NUMBER() OVER (ORDER BY s_score DESC) AS r
    FROM sparse_scores
    ORDER BY s_score DESC
    LIMIT %(pool)s
),
fused AS (
    SELECT chunk_id, SUM(1.0 / (%(rrf_k)s + r)) AS score
    FROM (SELECT * FROM dense UNION ALL SELECT * FROM sparse) u
    GROUP BY chunk_id
)
SELECT c.chunk_id, c.subject, c.class_level, c.chapter_code, c.chapter_title,
       c.section_title, c.page_number, c.content, f.score
FROM fused f JOIN ncert_chunks c USING (chunk_id)
ORDER BY f.score DESC
LIMIT %(k)s
"""


def boost_subject(passages: list[dict], subject: str | None, k: int) -> list[dict]:
    """Top-k of `passages`, nudging chunks from `subject` up by SUBJECT_BOOST (soft preference)."""
    if not subject:
        return passages[:k]
    ranked = sorted(
        passages,
        # score is a Postgres numeric, i.e. Decimal in psycopg: convert before adding a float
        key=lambda r: float(r.get("score") or 0.0) + (SUBJECT_BOOST if r.get("subject") == subject else 0.0),
        reverse=True,
    )
    return ranked[:k]


def hybrid_search(
    conn,
    question: str,
    *,
    subject: str | None = None,
    k: int = 5,
    pool: int = 30,
    qvec_override: list[float] | None = None,
) -> list[dict]:
    """Top-k chunks for a question, best first. Each result is a dict with
    chunk_id, subject, class_level, chapter_code, chapter_title, section_title,
    page_number, content, score."""
    effective_pool = max(pool, k)
    vec = qvec_override if qvec_override is not None else embed_query(question)
    qvec = to_pgvector(vec)
    with conn.cursor(row_factory=dict_row) as cur:
        # When filtering by subject, widen HNSW search so post-filtering does not
        # starve the dense candidate pool (pgvector default ef_search is 40).
        # Restore the previous setting afterwards so it does not leak across queries
        # sharing the same transaction.
        prev_ef: str | None = None
        adjusted_ef = False
        if subject is not None and not getattr(conn, "autocommit", False):
            ef_search = max(effective_pool * 4, 100)
            row = cur.execute("SELECT current_setting('hnsw.ef_search', true) AS val").fetchone()
            prev_ef = row["val"] if row else None
            cur.execute("SELECT set_config('hnsw.ef_search', %s, true)", (str(ef_search),))
            adjusted_ef = True
        try:
            cur.execute(
                HYBRID_SQL,
                {
                    "qtext": question,
                    "qvec": qvec,
                    "subj": subject,
                    "model": settings.embedding_model,
                    "pool": effective_pool,
                    "k": k,
                    "rrf_k": RRF_K,
                },
            )
            return cur.fetchall()
        finally:
            if adjusted_ef and prev_ef is not None:
                cur.execute("SELECT set_config('hnsw.ef_search', %s, true)", (prev_ef,))
