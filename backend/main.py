
import os
import logging
import re
from pathlib import Path
from uuid import uuid4
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

BASE = Path(__file__).resolve().parent.parent
load_dotenv(BASE / ".env")

from .rag import generate_answer, retrieve_chunks


# --------------------------------------------------
# Application configuration
# --------------------------------------------------

app = FastAPI(
    title="Sundarbans House RAG API",
    version="2.0.0",
    description=(
        "Conversational RAG API for Sundarbans House "
        "website content."
    ),
)

logging.basicConfig(level=logging.INFO)

allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://localhost:5173",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


# --------------------------------------------------
# Request models
# --------------------------------------------------

class ConversationMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)

    conversation_id: str | None = Field(
        default=None,
        max_length=100,
    )

    history: list[ConversationMessage] = Field(
        default_factory=list,
        max_length=8,
    )

    top_k: int = Field(default=5, ge=1, le=10)


# --------------------------------------------------
# Response models
# --------------------------------------------------

class Source(BaseModel):
    id: str
    chunk_id: str
    title: str
    url: str | None = None
    route: str | None = None
    distance: float


class ChatResponse(BaseModel):
    conversation_id: str
    answer: str
    sources: list[Source]


# --------------------------------------------------
# Citation utilities
# --------------------------------------------------

CITATION_PATTERN = re.compile(r"[【\[]S(\d+)[】\]]")


def build_cited_sources(
    answer: str,
    chunks: list[dict],
) -> list[Source]:

    cited_numbers = {
        int(number)
        for number in CITATION_PATTERN.findall(answer)
    }

    sources = []

    for index, chunk in enumerate(chunks, start=1):

        if index not in cited_numbers:
            continue

        metadata = chunk.get("metadata") or {}

        route = metadata.get("route")
        url = metadata.get("source_url")

        title = (
            metadata.get("title")
            or metadata.get("page_title")
            or route
            or "Sundarbans House website"
        )

        sources.append(
            Source(
                id=f"S{index}",
                chunk_id=str(chunk["chunk_id"]),
                title=str(title),
                url=url,
                route=route,
                distance=float(chunk["distance"]),
            )
        )

    return sources


def remove_invalid_citations(
    answer: str,
    chunks: list[dict],
) -> str:

    valid_labels = {
        f"S{index}"
        for index in range(1, len(chunks) + 1)
    }

    def replace_invalid(match):

        label = f"S{match.group(1)}"

        if label not in valid_labels:
            return ""

        return match.group(0)

    return CITATION_PATTERN.sub(
        replace_invalid,
        answer,
    )


# --------------------------------------------------
# Basic endpoints
# --------------------------------------------------

@app.get("/")
def root():
    return {
        "service": "Sundarbans House RAG API",
        "version": "2.0.0",
        "docs": "/docs",
    }


@app.get("/health")
def health():
    return {"status": "ok"}


# --------------------------------------------------
# Chat endpoint
# --------------------------------------------------

@app.post(
    "/api/chat",
    response_model=ChatResponse,
)
def chat(request: ChatRequest):

    conversation_id = (
        request.conversation_id or str(uuid4())
    )

    try:

        # Retrieve evidence using the current question.
        history = [
            message.model_dump()
            for message in request.history
]

        chunks = retrieve_chunks(
            question=request.question,
            top_k=request.top_k,
            history=history,
        )

        # Generate answer using evidence and conversation context.
        answer = generate_answer(
            question=request.question,
            chunks=chunks,
            history=history,
        )

        # Validate citation labels against retrieved chunks.
        answer = remove_invalid_citations(
            answer,
            chunks,
        )

        # Return only cited sources.
        sources = build_cited_sources(
            answer,
            chunks,
        )

        return ChatResponse(
            conversation_id=conversation_id,
            answer=answer,
            sources=sources,
        )

    except Exception:

        logging.exception("Chat endpoint failed")

        raise HTTPException(
            status_code=500,
            detail="Unable to process your question right now.",
        )
