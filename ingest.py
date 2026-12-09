"""Create Gemini Embedding 2 vectors and upsert chunks into Neon pgvector."""
import json
import os
import sys
import time
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from google import genai
from google.genai import types

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")
CHUNKS_FILE = BASE / os.getenv("CHUNKS_FILE", "chunks.jsonl")
MODEL = os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-2")
DIMENSIONS = int(os.getenv("EMBEDDING_DIMENSIONS", "768"))
BATCH_SIZE = int(os.getenv("EMBED_BATCH_SIZE", "8"))
DATABASE_URL = os.getenv("DATABASE_URL")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")


def load_chunks():
    rows = []
    with CHUNKS_FILE.open(encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            if not line.strip():
                continue
            item = json.loads(line)
            if not item.get("chunk_id") or not item.get("text", "").strip():
                raise ValueError(f"Invalid chunk at line {line_no}")
            rows.append(item)
    if not rows:
        raise ValueError("chunks.jsonl is empty")
    if len({r["chunk_id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate chunk_id values found")
    return rows


def embed_batch(client, records):
    # Gemini Embedding 2 uses task/title text inline rather than task_type config.
    # For Gemini Embedding 2, plain strings in a list can be interpreted as
    # multiple parts of ONE input and therefore produce one aggregated vector.
    # Wrap each chunk in its own Content object to request one vector per chunk.
    contents = [
        types.Content(parts=[types.Part.from_text(
            text=f"title: Sundarbans House — {r.get('category', 'website')} | text: {r['text']}"
        )])
        for r in records
    ]
    for attempt in range(5):
        try:
            response = client.models.embed_content(
                model=MODEL,
                contents=contents,
                config=types.EmbedContentConfig(output_dimensionality=DIMENSIONS),
            )
            vectors = [e.values for e in (response.embeddings or [])]
            if len(vectors) != len(records):
                raise RuntimeError(f"Gemini returned {len(vectors)} vectors for {len(records)} chunks")
            for vector in vectors:
                if len(vector) != DIMENSIONS:
                    raise ValueError(f"Expected {DIMENSIONS} dimensions, received {len(vector)}")
            return vectors
        except Exception as exc:
            if attempt == 4:
                raise
            wait = min(2 ** attempt, 16)
            print(
                f"Embedding request failed ({type(exc).__name__}: {exc}); "
                f"retrying in {wait}s (attempt {attempt + 2}/5)"
            )
            time.sleep(wait)


def main():
    if not DATABASE_URL:
        sys.exit("DATABASE_URL missing. Configure it in .env")
    if not GEMINI_API_KEY:
        sys.exit("GEMINI_API_KEY missing. Create a key in Google AI Studio and add it to .env")
    records = load_chunks()
    client = genai.Client(api_key=GEMINI_API_KEY)
    print(f"Loaded {len(records)} chunks; model={MODEL}; dimensions={DIMENSIONS}")

    # Validate model/key/dimension before touching the database.
    probe = client.models.embed_content(
        model=MODEL,
        contents="title: Sundarbans House | text: IIT Madras BS student house",
        config=types.EmbedContentConfig(output_dimensionality=DIMENSIONS),
    )
    probe_vector = probe.embeddings[0].values
    if len(probe_vector) != DIMENSIONS:
        raise ValueError(f"Expected {DIMENSIONS} dimensions, got {len(probe_vector)}")
    print(f"Gemini embedding verified: {len(probe_vector)} dimensions")

    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
            cur.execute(f"""
                CREATE TABLE IF NOT EXISTS sundarbans_chunks (
                    chunk_id TEXT PRIMARY KEY,
                    content TEXT NOT NULL,
                    metadata JSONB NOT NULL DEFAULT '{{}}'::jsonb,
                    embedding VECTOR({DIMENSIONS}) NOT NULL,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """)
        conn.commit()

        for start in range(0, len(records), BATCH_SIZE):
            batch = records[start:start + BATCH_SIZE]
            vectors = embed_batch(client, batch)
            with conn.cursor() as cur:
                for item, vector in zip(batch, vectors):
                    metadata = {
                        "page_id": item.get("page_id", ""),
                        "route": item.get("route", ""),
                        "category": item.get("category", ""),
                        "source_url": item.get("source_url", ""),
                        "section_index": item.get("section_index", 0),
                        "embedding_model": MODEL,
                        "embedding_dimensions": DIMENSIONS,
                    }
                    literal = "[" + ",".join(str(float(v)) for v in vector) + "]"
                    cur.execute("""
                        INSERT INTO sundarbans_chunks
                            (chunk_id, content, metadata, embedding, updated_at)
                        VALUES (%s, %s, %s::jsonb, %s::vector, NOW())
                        ON CONFLICT (chunk_id) DO UPDATE SET
                            content = EXCLUDED.content,
                            metadata = EXCLUDED.metadata,
                            embedding = EXCLUDED.embedding,
                            updated_at = NOW()
                    """, (item["chunk_id"], item["text"], json.dumps(metadata), literal))
            conn.commit()
            done = min(start + len(batch), len(records))
            print(f"Stored {done}/{len(records)} chunks")
            time.sleep(0.25)

    print(f"Done: {len(records)} chunks upserted into Neon table sundarbans_chunks.")


if __name__ == "__main__":
    main()
