# Sundarbans RAG ingestion — Gemini Embedding 2 + Neon pgvector

This is the embedding ingestion and semantic retrieval stage for the 10 successfully crawled Sundarbans pages (62 prepared chunks).

## Architecture and deployment constraints

- **Embeddings:** Google Gemini API, model `gemini-embedding-2`
- **Vector dimension:** 768 (`output_dimensionality=768`)
- **Vector store:** Neon PostgreSQL + pgvector (`VECTOR(768)`)
- **GitHub:** source code only; never store API keys or database credentials
- **Ollama:** not used in this pipeline
- **Cost rule:** use free tiers only where available; verify current quotas/pricing and hosting limits before production deployment. Do not assume free tier availability or expose credentials.

Gemini Embedding 2 supports configurable output dimensions, including 768. Both ingestion and query embedding use the same model and dimension. For Embedding 2, task intent is included inline in text (document title/text and query prefix), rather than relying on a `task_type` parameter.

## 1. Requirements

- Python 3.10+
- Google AI Studio Gemini API key
- Neon PostgreSQL database with permission to enable `vector`

Create a key in Google AI Studio. Keep it private.

## 2. Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set `GEMINI_API_KEY` and `DATABASE_URL`. Use the Neon connection string with `sslmode=require`. Never commit `.env`.

## 3. Ingest chunks

```bash
python ingest.py
```

The script validates the Gemini key/model/dimension before creating the table. It batches the 62 records, then upserts by `chunk_id`, so reruns update existing records rather than duplicating them.

## 4. Test retrieval

```bash
python search.py "What is Sundarbans House?"
python search.py "How can I verify a certificate?" --top-k 5
python search.py "Who are the current office bearers?" --category current_teams
```

## Notes

- Ingestion calls the Gemini API and writes vectors to Neon. It does not require Ollama or a local inference server.
- Search calls Gemini to embed the user's query, then retrieves nearest chunks from Neon.
- This is semantic retrieval, not yet a complete answer-generating chatbot API. The FastAPI + answer-generation stage comes next.
- The dataset contains 10 successful routes. `/resources`, `/events`, and `/teams/legacy/2023-24` remain uncrawled; do not assume those pages are covered.
- Check Google AI Studio's current free-tier eligibility, rate limits, and data-use terms before relying on it for production.


### Gemini Embedding 2 batch note

The ingestion script wraps each chunk in its own `types.Content` object. This is
important: for Gemini Embedding 2, a list of plain strings/parts can be treated
as one combined multimodal input and return one aggregated embedding. Separate
`Content` objects request separate embeddings, one per chunk.
