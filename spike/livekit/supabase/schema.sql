-- The memory table the spike uses. Run in the Supabase SQL editor, or let
-- `spike.livekit.memory.PgVectorMemory` create it on first connect.
create extension if not exists vector;

create table if not exists redwater_turns (
    id         bigserial primary key,
    session_id text not null,
    role       text not null,
    content    text not null,
    embedding  vector(384) not null,
    created_at timestamptz not null default now()
);

create index if not exists redwater_turns_session on redwater_turns (session_id);
create index if not exists redwater_turns_vec
    on redwater_turns using hnsw (embedding vector_cosine_ops);
