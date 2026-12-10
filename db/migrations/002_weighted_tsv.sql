-- Upgrade content_tsv to index chapter_title + section_title (weight A)
-- alongside content (weight B). Safe to run more than once.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM pg_attribute a
        JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
        WHERE a.attrelid = 'ncert_chunks'::regclass
          AND a.attname = 'content_tsv'
          AND pg_get_expr(d.adbin, d.adrelid) NOT LIKE '%chapter_title%'
    ) THEN
        DROP INDEX IF EXISTS idx_ncert_chunks_tsv;
        ALTER TABLE ncert_chunks DROP COLUMN content_tsv;
        ALTER TABLE ncert_chunks ADD COLUMN content_tsv TSVECTOR GENERATED ALWAYS AS (
            setweight(to_tsvector('english', coalesce(chapter_title, '') || ' ' || coalesce(section_title, '')), 'A') ||
            setweight(to_tsvector('english', content), 'B')
        ) STORED;
        CREATE INDEX idx_ncert_chunks_tsv ON ncert_chunks USING GIN (content_tsv);
    END IF;
END $$;
