
import os
from pathlib import Path
from typing import Any

import psycopg
from dotenv import load_dotenv
from google import genai
from google.genai import types
from groq import Groq


# --------------------------------------------------
# Environment configuration
# --------------------------------------------------

BASE = Path(__file__).resolve().parent.parent
load_dotenv(BASE / ".env")

DATABASE_URL = os.getenv("DATABASE_URL")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

EMBED_MODEL = os.getenv(
    "GEMINI_EMBED_MODEL",
    "gemini-embedding-2"
)

EMBEDDING_DIMENSIONS = int(
    os.getenv("EMBEDDING_DIMENSIONS", "768")
)

GROQ_API_KEY = os.getenv("GROQ_API_KEY")

GROQ_MODEL = os.getenv(
    "GROQ_CHAT_MODEL",
    "openai/gpt-oss-120b"
)


# --------------------------------------------------
# Validate configuration
# --------------------------------------------------

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is missing.")

if not GEMINI_API_KEY:
    raise RuntimeError("GEMINI_API_KEY is missing.")

if not GROQ_API_KEY:
    raise RuntimeError("GROQ_API_KEY is missing.")


# --------------------------------------------------
# Initialize API clients
# --------------------------------------------------

genai_client = genai.Client(
    api_key=GEMINI_API_KEY
)

groq_client = Groq(
    api_key=GROQ_API_KEY
)


# --------------------------------------------------
# 1. Conversation history utilities
# --------------------------------------------------

def normalize_history(
    history: list[dict[str, str]] | None,
) -> list[dict[str, str]]:

    if not history:
        return []

    normalized = []

    for message in history[-8:]:

        role = message.get("role")
        content = str(message.get("content", "")).strip()

        if role not in ("user", "assistant"):
            continue

        if not content:
            continue

        normalized.append({
            "role": role,
            "content": content[:4000],
        })

    return normalized


# --------------------------------------------------
# 2. Contextualize follow-up questions
# --------------------------------------------------

def contextualize_question(
    question: str,
    history: list[dict[str, str]] | None = None,
) -> str:

    history = normalize_history(history)

    # No need for an additional Groq call for new conversations.
    if not history:
        return question

    history_text = "\n".join(
        f"{message['role'].upper()}: {message['content']}"
        for message in history
    )

    try:

        response = groq_client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": """
You rewrite follow-up questions into standalone search queries.

Rules:
- Preserve the user's actual intent.
- Use conversation history only to resolve references
  such as "he", "she", "that", "what about", or "which one".
- Do not answer the question.
- Do not add facts that are not present in the question
  or conversation history.
- Keep important names, dates, and years.
- Return only the rewritten search query.
- If the question is already standalone, return it unchanged.
"""
                },
                {
                    "role": "user",
                    "content": (
                        f"Conversation history:\n{history_text}\n\n"
                        f"Latest question:\n{question}"
                    ),
                },
            ],
            temperature=0,
            max_tokens=150,
        )

        rewritten = (
            response.choices[0].message.content or ""
        ).strip()

        if not rewritten:
            return question

        # Avoid unexpectedly large or malformed query rewrites.
        if len(rewritten) > 1000:
            return question

        return rewritten.strip('"').strip()

    except Exception:
        # Retrieval should still work if contextualization fails.
        return question


# --------------------------------------------------
# 3. Query embedding using Gemini
# --------------------------------------------------

def embed_question(question: str) -> list[float]:

    response = genai_client.models.embed_content(
        model=EMBED_MODEL,
        contents=question,
        config=types.EmbedContentConfig(
            output_dimensionality=EMBEDDING_DIMENSIONS,
        ),
    )

    if not response.embeddings:
        raise RuntimeError(
            "Gemini returned no query embedding."
        )

    vector = response.embeddings[0].values

    if len(vector) != EMBEDDING_DIMENSIONS:
        raise RuntimeError(
            f"Expected {EMBEDDING_DIMENSIONS} dimensions, "
            f"got {len(vector)}."
        )

    return [float(value) for value in vector]


# --------------------------------------------------
# 4. Retrieve relevant chunks from Neon PostgreSQL
# --------------------------------------------------

def retrieve_chunks(
    question: str,
    top_k: int = 5,
    history: list[dict[str, str]] | None = None,
) -> list[dict[str, Any]]:

    search_query = contextualize_question(
        question,
        history,
    )

    vector = embed_question(search_query)

    vector_literal = (
        "[" + ",".join(map(str, vector)) + "]"
    )

    sql = """
        SELECT
            chunk_id,
            content,
            metadata,
            embedding <=> %s::vector AS distance
        FROM sundarbans_chunks
        ORDER BY embedding <=> %s::vector
        LIMIT %s
    """

    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:

            cur.execute(
                sql,
                (
                    vector_literal,
                    vector_literal,
                    max(1, min(top_k, 10)),
                ),
            )

            rows = cur.fetchall()

    results = []

    for chunk_id, content, metadata, distance in rows:

        metadata = metadata or {}

        results.append({
            "chunk_id": chunk_id,
            "content": content,
            "metadata": metadata,
            "distance": float(distance),
        })

    return results


# --------------------------------------------------
# 5. Generate answer using Groq
# --------------------------------------------------

def generate_answer(
    question: str,
    chunks: list[dict[str, Any]],
    history: list[dict[str, str]] | None = None,
) -> str:

    from .prompts import SYSTEM_INSTRUCTION

    if not chunks:
        return (
            "I couldn't find relevant information "
            "in the available Sundarbans House pages."
        )

    history = normalize_history(history)

    history_text = "\n".join(
        f"{message['role'].upper()}: {message['content']}"
        for message in history
    )

    if not history_text:
        history_text = "No previous conversation."

    # Build evidence context.
    context_parts = []

    question_lower = question.lower()

    asks_history = any(
        word in question_lower
        for word in [
            "historical",
            "history",
            "previous",
            "past",
            "former",
            "old",
            "2021",
            "2022",
            "2023",
            "2024",
            "2025",
        ]
    )

    for index, chunk in enumerate(chunks, start=1):

        metadata = chunk.get("metadata") or {}

        route = metadata.get("route", "unknown route")
        source_url = metadata.get("source_url", "")

        is_historical = (
            "legacy" in route.lower()
            or "legacy" in source_url.lower()
        )

        if is_historical and not asks_history:
            source_status = (
                "HISTORICAL - DO NOT USE AS CURRENT INFORMATION"
            )
        elif is_historical:
            source_status = "HISTORICAL"
        else:
            source_status = "GENERAL WEBSITE CONTENT"

        context_parts.append(
            f"[S{index}]\n"
            f"Status: {source_status}\n"
            f"Page: {route}\n"
            f"URL: {source_url}\n"
            f"Content:\n{chunk['content']}"
        )

    context = "\n\n---\n\n".join(context_parts)

    prompt = f"""
Conversation history:
{history_text}

Latest user question:
{question}

Retrieved reference material:

{context}

Instructions:

1. Answer the latest question, using history only to understand
   conversational references.
2. Treat retrieved reference material as the only factual evidence.
3. Never treat previous assistant answers as verified evidence.
4. Follow the historical/current source status labels.
5. Do not use historical information as current information.
6. Cite supporting sources using [S1], [S2], etc.
7. Only cite sources that support the associated statements.
8. Never invent source labels.
9. If evidence is insufficient, clearly say so.
10. Do not invent details to make an answer complete.
"""

    response = groq_client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[
            {
                "role": "system",
                "content": SYSTEM_INSTRUCTION,
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
        temperature=0.1,
        max_tokens=1024,
    )

    answer = (
        response.choices[0].message.content or ""
    ).strip()

    return answer or (
        "I couldn't generate an answer "
        "from the available information."
    )
