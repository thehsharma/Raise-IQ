"""Module N - answering questions from company documents.

The retrieval half is deterministic (``app.domain.retrieval``). This module
composes an answer from what was retrieved, under one rule:

    NEVER ANSWER BEYOND THE RETRIEVED TEXT.

If the documents do not cover the question, the honest answer is "the company
documents do not cover this" - not a plausible-sounding paragraph. Staff act on
what this returns, so an invented policy is worse than no answer.

Two answer styles:

- **Mock mode** quotes the matching passages directly. It is extractive, so it
  is incapable of inventing anything.
- **Live mode** asks a model to answer *using only the supplied passages*, and
  to say it cannot when they do not cover the question.

Both always return citations.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import AIMode, get_settings
from app.domain.retrieval import RetrievalIndex, SearchHit, build_index
from app.models import KnowledgeDocument

logger = logging.getLogger("raiseiq.knowledge")

INSUFFICIENT_INFORMATION = (
    "The company documents available to RaiseIQ do not cover this question. "
    "Rather than guess, nothing has been answered. Upload the relevant "
    "reference document, or ask someone who knows."
)

_LIVE_SYSTEM_PROMPT = """
You answer questions about a bright bar manufacturer's internal procedures,
using ONLY the document extracts supplied to you in the user message.

Absolute rules:

1. Use nothing but the supplied extracts. Not your general knowledge of
   steel, not what is typical in the industry, not what sounds reasonable.
2. If the extracts do not answer the question, say exactly that. A wrong
   answer about company policy is far more damaging than no answer, because
   staff will act on it.
3. Quote or closely paraphrase the extracts, and refer to the document titles.
4. Be brief. Two or three sentences is usually enough.
""".strip()


@dataclass
class Citation:
    document_id: int
    document_title: str
    doc_type: str | None
    excerpt: str
    score: float
    matched_terms: list[str]


@dataclass
class KnowledgeAnswer:
    """An answer, its sources, and an honest account of its confidence."""

    question: str
    answered: bool
    answer: str
    citations: list[Citation] = field(default_factory=list)
    mode: str = "mock"
    confidence: float = 0.0
    notes: list[str] = field(default_factory=list)


def load_index(db: Session) -> RetrievalIndex:
    """Build the search index from the stored documents.

    Rebuilt per request. With tens of documents that costs under a
    millisecond, and it means an uploaded document is searchable immediately
    with no cache to invalidate. If the corpus grows into the thousands, this
    is the line to change.
    """
    documents = db.scalars(select(KnowledgeDocument).order_by(KnowledgeDocument.id))
    return build_index(list(documents))


def _to_citations(hits: list[SearchHit]) -> list[Citation]:
    return [
        Citation(
            document_id=hit.passage.document_id,
            document_title=hit.passage.document_title,
            doc_type=hit.passage.doc_type,
            excerpt=hit.passage.text.strip()[:600],
            score=hit.score,
            matched_terms=hit.matched_terms,
        )
        for hit in hits
    ]


def ask(db: Session, question: str, *, limit: int = 4) -> KnowledgeAnswer:
    """Answer a question from company documents, with citations."""
    settings = get_settings()
    index = load_index(db)

    if not index.passages:
        return KnowledgeAnswer(
            question=question,
            answered=False,
            answer=(
                "No company documents have been uploaded yet, so there is "
                "nothing to search."
            ),
            mode=settings.ai_mode.value,
        )

    hits = index.search(question, limit=limit)

    if not index.is_relevant(question, hits):
        return KnowledgeAnswer(
            question=question,
            answered=False,
            answer=INSUFFICIENT_INFORMATION,
            # The near-misses are still shown, clearly marked as *not* an
            # answer, so a user can see what was searched rather than being
            # told a flat "no" with no way to check.
            citations=_to_citations(hits[:2]),
            mode=settings.ai_mode.value,
            confidence=round(index.weighted_coverage(question, hits[0]), 3) if hits else 0.0,
            notes=["These extracts were the closest matches, but they do not answer the question."],
        )

    citations = _to_citations(hits)
    confidence = round(index.weighted_coverage(question, hits[0]), 3)

    if settings.ai_mode is AIMode.LIVE:
        answer, note = _live_answer(question, citations)
        notes = [note] if note else []
    else:
        answer = _extractive_answer(citations)
        notes = [
            "Offline mode: this answer quotes the matching passages directly "
            "rather than summarising them, so it cannot introduce anything the "
            "documents do not say."
        ]

    return KnowledgeAnswer(
        question=question,
        answered=True,
        answer=answer,
        citations=citations,
        mode=settings.ai_mode.value,
        confidence=confidence,
        notes=notes,
    )


def _extractive_answer(citations: list[Citation]) -> str:
    """Quote the best passages. Extractive, so nothing can be invented."""
    best = citations[0]
    lines = [
        f"According to {best.document_title}:",
        "",
        best.excerpt.strip(),
    ]
    if len(citations) > 1:
        others = ", ".join(c.document_title for c in citations[1:])
        lines += ["", f"Related material was also found in: {others}."]
    return "\n".join(lines)


def _live_answer(question: str, citations: list[Citation]) -> tuple[str, str | None]:
    """Ask a model to answer using only the retrieved extracts."""
    settings = get_settings()
    if not settings.ai_api_key:
        return _extractive_answer(citations), "No API key configured; quoted the sources instead."

    try:
        import anthropic

        client = anthropic.Anthropic(api_key=settings.ai_api_key, timeout=45.0)
        extracts = "\n\n".join(
            f"[{index}] {c.document_title}\n{c.excerpt}"
            for index, c in enumerate(citations, start=1)
        )
        response = client.messages.create(
            model=settings.ai_model,
            max_tokens=1000,
            system=_LIVE_SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Question: {question}\n\n"
                        f"Document extracts:\n\n{extracts}\n\n"
                        "Answer using only these extracts."
                    ),
                }
            ],
        )
        text = "".join(block.text for block in response.content if block.type == "text")
        return text.strip() or _extractive_answer(citations), None

    except Exception as exc:  # noqa: BLE001 - fall back rather than fail
        logger.warning("Live knowledge answer failed: %s: %s", type(exc).__name__, exc)
        return (
            _extractive_answer(citations),
            "The AI service was unavailable, so the source passages are quoted directly.",
        )
