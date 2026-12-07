# Sundarbans House RAG chatbot

Conversational RAG assistant for the IIT Madras BS Sundarbans House website.

## Architecture

- **Frontend:** React + Vite in `sundarbans-react/`
- **API:** FastAPI in `backend/`, deployed on Vercel
- **Embeddings:** Gemini Embedding 2, 768 dimensions
- **Vector store:** Neon PostgreSQL + pgvector (`sundarbans_chunks`)
- **Answer generation:** Groq (`openai/gpt-oss-120b` by default)

## Backend local setup

Use Python 3.12+ and install the API dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a root `.env` file (never commit it) with:

```env
GEMINI_API_KEY=your_gemini_key
GROQ_API_KEY=your_groq_key
DATABASE_URL=your_neon_connection_string
GEMINI_EMBED_MODEL=gemini-embedding-2
EMBEDDING_DIMENSIONS=768
GROQ_CHAT_MODEL=openai/gpt-oss-120b
CORS_ORIGINS=http://localhost:5173
```

Run locally:

```bash
uvicorn backend.main:app --reload
```

API endpoints:
- `GET /health`
- `GET /docs`
- `POST /api/chat`

## Website crawling and ingestion

Crawling and ingestion dependencies are separate from the API runtime so Vercel does not install the crawler stack for each deployment.

```bash
pip install -r requirements-ingestion.txt
cp .env.example .env
python crawler.py
python extractor.py
python ingest.py
```

The prepared dataset currently covers 10 successfully crawled routes and 62 chunks. `/resources`, `/events`, and `/teams/legacy/2023-24` were not successfully crawled; do not assume those pages are covered.

## Frontend local setup

```bash
cd sundarbans-react
npm install
cp .env.example .env.local
npm run dev
```

Set `VITE_API_BASE_URL` to the FastAPI base URL. For local development, use `http://127.0.0.1:8000`.

## Vercel deployment

The repository root is the FastAPI project. Vercel reads `pyproject.toml` (`backend.main:app`) and root `requirements.txt` for the API runtime.

Create a separate Vercel project for the frontend with Root Directory `sundarbans-react`, Framework Preset `Vite`, Build Command `npm run build`, and Output Directory `dist`.

Set backend environment variables in the backend Vercel project: `GEMINI_API_KEY`, `GROQ_API_KEY`, `DATABASE_URL`, `GEMINI_EMBED_MODEL`, `EMBEDDING_DIMENSIONS`, `GROQ_CHAT_MODEL`, and `CORS_ORIGINS`. Set only `VITE_API_BASE_URL` in the frontend project. Never put provider keys or database credentials in frontend variables.

## Security

- Keep `.env` and `.env.*` out of Git.
- Use `.env.example` only for placeholders.
- Rotate any credentials that have been exposed.
