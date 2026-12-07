"""Semantic search in Neon using Gemini Embedding 2 query vectors."""
import argparse
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from google import genai
from google.genai import types

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")
DATABASE_URL = os.getenv("DATABASE_URL")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-2")
DIMENSIONS = int(os.getenv("EMBEDDING_DIMENSIONS", "768"))


def main():
    parser = argparse.ArgumentParser(description="Search Sundarbans knowledge base")
    parser.add_argument("question", help="Question to search for")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--category")
    args = parser.parse_args()
    if not DATABASE_URL or not GEMINI_API_KEY:
        raise SystemExit("Set DATABASE_URL and GEMINI_API_KEY in .env")
    client = genai.Client(api_key=GEMINI_API_KEY)
    response = client.models.embed_content(
    model=MODEL,
    contents=args.question,
    config=types.EmbedContentConfig(
        output_dimensionality=DIMENSIONS,
        task_type="RETRIEVAL_QUERY",
    ),
)
    vector = response.embeddings[0].values
    if len(vector) != DIMENSIONS:
        raise SystemExit(f"Expected {DIMENSIONS} dimensions, got {len(vector)}")
    literal = "[" + ",".join(str(float(v)) for v in vector) + "]"

    sql = """SELECT chunk_id, content, metadata,
                     embedding <=> %s::vector AS distance
              FROM sundarbans_chunks"""
    params = [literal]
    if args.category:
        sql += " WHERE metadata->>'category' = %s"
        params.append(args.category)
    sql += " ORDER BY embedding <=> %s::vector LIMIT %s"
    params.extend([literal, max(1, min(args.top_k, 20))])

    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
    if not rows:
        print("No matching chunks found.")
        return
    for rank, (chunk_id, content, metadata, distance) in enumerate(rows, 1):
        print(f"\n[{rank}] {chunk_id} | route={metadata.get('route')} | category={metadata.get('category')} | distance={distance:.4f}")
        print(f"Source: {metadata.get('source_url')}")
        print(content)


if __name__ == "__main__":
    main()
