CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS chunks_conhecimento (
    id TEXT PRIMARY KEY,
    texto TEXT NOT NULL,
    origem TEXT NOT NULL,
    embedding vector(1536) NOT NULL,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS chunks_conhecimento_embedding_hnsw_idx
    ON chunks_conhecimento
    USING hnsw (embedding vector_cosine_ops);

CREATE INDEX IF NOT EXISTS chunks_conhecimento_origem_idx
    ON chunks_conhecimento (origem);
