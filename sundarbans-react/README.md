# Sundarbans House — React Frontend

A complete React + Vite frontend for the Sundarbans House RAG chatbot. It connects to the existing FastAPI endpoint `POST /api/chat`.

## Requirements
- Node.js 18+
- npm
- FastAPI backend running locally or a deployed backend URL

## Setup

```bash
npm install
cp .env.example .env.local
npm run dev
```

Open http://localhost:5173.

## Backend configuration

Set `VITE_API_BASE_URL` in `.env.local`:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

The frontend sends requests to `${VITE_API_BASE_URL}/api/chat`.

Expected request:

```json
{
  "question": "Who is the current Secretary?",
  "conversation_id": "browser-session-id",
  "history": [],
  "top_k": 5
}
```

Expected response:

```json
{
  "conversation_id": "browser-session-id",
  "answer": "The answer is ... 【S1】",
  "sources": [
    {
      "id": "S1",
      "chunk_id": "teams_0021",
      "title": "/teams",
      "url": "https://sundarbans.iitmbs.org/#/teams",
      "route": "/teams",
      "distance": 0.2
    }
  ]
}
```

## Features
- Responsive React interface
- Chat history and follow-up questions
- Conversation persistence in local storage
- Inline source citations and clickable source cards
- New chat, retry, copy answer, loading and error states
- Markdown rendering for formatted answers

## Important
- Configure CORS on FastAPI to allow `http://localhost:5173`.
- Never put Gemini, Groq, database, or other private credentials in frontend environment variables.
- This frontend does not include or replace the FastAPI RAG backend.
