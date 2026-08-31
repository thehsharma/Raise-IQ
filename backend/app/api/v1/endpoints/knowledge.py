"""Knowledge base endpoints (Module N)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession, require_roles
from app.core.errors import InvalidInputError, NotFoundError
from app.models import AuditAction, KnowledgeDocument, UserRole
from app.schemas.knowledge import (
    AskRequest,
    AskResponse,
    CitationResponse,
    DocumentCreate,
    DocumentResponse,
)
from app.services import audit, files, knowledge

router = APIRouter(prefix="/knowledge", tags=["knowledge base"])

MANAGE_ROLES = (UserRole.ADMIN, UserRole.MANAGEMENT)


def _to_response(document: KnowledgeDocument) -> DocumentResponse:
    return DocumentResponse(
        id=document.id,
        title=document.title,
        doc_type=document.doc_type,
        filename=document.filename,
        is_demo_data=document.is_demo_data,
        created_at=document.created_at,
        character_count=len(document.content),
    )


@router.get("/documents", response_model=list[DocumentResponse], summary="List documents")
def list_documents(
    db: DbSession, _user: CurrentUser, doc_type: str | None = Query(default=None)
) -> list[DocumentResponse]:
    statement = select(KnowledgeDocument).order_by(KnowledgeDocument.title)
    if doc_type:
        statement = statement.where(KnowledgeDocument.doc_type == doc_type)
    return [_to_response(d) for d in db.scalars(statement)]


@router.post(
    "/documents",
    response_model=DocumentResponse,
    status_code=201,
    summary="Add a reference document",
    dependencies=[Depends(require_roles(*MANAGE_ROLES))],
)
def create_document(
    payload: DocumentCreate, db: DbSession, actor: CurrentUser
) -> DocumentResponse:
    document = KnowledgeDocument(
        title=payload.title,
        doc_type=payload.doc_type,
        content=payload.content,
        uploaded_by_id=actor.id,
        is_demo_data=False,
    )
    db.add(document)
    db.flush()
    audit.record(
        db, action=AuditAction.CREATE, entity_type="knowledge_document",
        entity_id=document.id, user=actor, summary=f"Added document '{payload.title}'",
    )
    db.commit()
    db.refresh(document)
    return _to_response(document)


@router.post(
    "/documents/upload",
    response_model=DocumentResponse,
    status_code=201,
    summary="Upload a reference document",
    dependencies=[Depends(require_roles(*MANAGE_ROLES))],
)
def upload_document(
    db: DbSession,
    actor: CurrentUser,
    file: UploadFile = File(...),
    title: str | None = None,
    doc_type: str | None = None,
) -> DocumentResponse:
    """Upload a PDF, spreadsheet or text file as a reference document.

    The same upload validation the RFQ intake uses applies here, so a document
    library cannot become a way around the file checks.
    """
    stored = files.store_upload(file.filename or "document", file.file.read())
    if not stored.extracted_text.strip():
        raise InvalidInputError(
            stored.extraction_note
            or "No readable text could be extracted from this file."
        )

    document = KnowledgeDocument(
        title=title or stored.original_filename,
        doc_type=doc_type,
        filename=stored.original_filename,
        content=stored.extracted_text,
        uploaded_by_id=actor.id,
        is_demo_data=False,
    )
    db.add(document)
    db.flush()
    audit.record(
        db, action=AuditAction.CREATE, entity_type="knowledge_document",
        entity_id=document.id, user=actor,
        summary=f"Uploaded document '{document.title}'",
    )
    db.commit()
    db.refresh(document)
    return _to_response(document)


@router.delete(
    "/documents/{document_id}",
    status_code=204,
    summary="Remove a reference document",
    dependencies=[Depends(require_roles(*MANAGE_ROLES))],
)
def delete_document(document_id: int, db: DbSession, actor: CurrentUser) -> None:
    document = db.get(KnowledgeDocument, document_id)
    if document is None:
        raise NotFoundError(f"No document with id {document_id}.")
    title = document.title
    db.delete(document)
    audit.record(
        db, action=AuditAction.DELETE, entity_type="knowledge_document",
        entity_id=document_id, user=actor, summary=f"Removed document '{title}'",
    )
    db.commit()


@router.post("/ask", response_model=AskResponse, summary="Ask a question of company documents")
def ask(payload: AskRequest, db: DbSession, _user: CurrentUser) -> AskResponse:
    """Answer a question using only the uploaded company documents.

    Every answer carries citations. When the documents do not cover the
    question, the endpoint says so rather than producing something plausible -
    an invented internal policy is worse than no answer, because staff will act
    on it.
    """
    result = knowledge.ask(db, payload.question, limit=payload.limit)
    return AskResponse(
        question=result.question,
        answered=result.answered,
        answer=result.answer,
        citations=[
            CitationResponse(
                document_id=c.document_id,
                document_title=c.document_title,
                doc_type=c.doc_type,
                excerpt=c.excerpt,
                score=c.score,
                matched_terms=c.matched_terms,
            )
            for c in result.citations
        ],
        mode=result.mode,
        confidence=result.confidence,
        notes=result.notes,
    )
