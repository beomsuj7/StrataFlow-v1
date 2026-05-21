"""
Notes Router -- Trading Journal & Research Notes CRUD

Thin Presentation Controller.
모든 비즈니스 로직은 NoteService(Application Layer)에 위임한다.

Endpoints:
  GET    /notes          -> List user's notes (paginated, filterable)
  POST   /notes          -> Create a new note
  GET    /notes/summary  -> Get note counts by type
  GET    /notes/{id}     -> Get a single note by ID
  PUT    /notes/{id}     -> Update a note
  DELETE /notes/{id}     -> Delete a note
  POST   /notes/{id}/pin -> Toggle pin status
"""
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field

from shared.core.logger import get_logger
from app.api.dependencies import get_note_service
from app.application.services.note_service import NoteService
from app.domain.entities.note import Note
from app.infrastructure.security import RequireRead, RequireTrade, get_current_user, User

logger = get_logger(__name__)

router = APIRouter(prefix="/notes", tags=["Notes & Journal"])


# ============================================================================
# SCHEMAS
# ============================================================================

class NoteResponse(BaseModel):
    note_id: int
    user_id: int
    symbol: Optional[str] = None
    order_id: Optional[str] = None
    trade_id: Optional[str] = None
    note_type: str
    title: str
    content: str
    tags: List[str] = []
    is_pinned: bool = False
    is_archived: bool = False
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class NoteListResponse(BaseModel):
    items: List[NoteResponse]
    total: int
    page: int
    page_size: int


class NoteSummaryResponse(BaseModel):
    total: int
    by_type: dict
    pinned: int
    archived: int


class CreateNoteRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1)
    note_type: str = Field(default="other")
    symbol: Optional[str] = None
    order_id: Optional[str] = None
    trade_id: Optional[str] = None
    tags: List[str] = []


class UpdateNoteRequest(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    note_type: Optional[str] = None
    symbol: Optional[str] = None
    tags: Optional[List[str]] = None
    is_archived: Optional[bool] = None


# ============================================================================
# HELPERS
# ============================================================================

def _note_to_response(note: Note) -> NoteResponse:
    """도메인 엔티티를 프레젠테이션 응답으로 변환한다."""
    return NoteResponse(
        note_id=note.note_id,
        user_id=note.user_id,
        symbol=note.symbol,
        order_id=note.order_id,
        trade_id=note.trade_id,
        note_type=note.note_type.value if hasattr(note.note_type, "value") else str(note.note_type),
        title=note.title,
        content=note.content,
        tags=note.tags if note.tags else [],
        is_pinned=note.is_pinned or False,
        is_archived=note.is_archived or False,
        created_at=note.created_at,
        updated_at=note.updated_at,
    )


# ============================================================================
# ENDPOINTS
# ============================================================================

@router.get(
    "/summary",
    response_model=NoteSummaryResponse,
    dependencies=[Depends(RequireRead())],
    summary="Get Note Summary",
)
async def get_notes_summary(
    service: NoteService = Depends(get_note_service),
    current_user: User = Depends(get_current_user),
):
    """Get summary counts of user's notes by type, pinned, archived."""
    summary = await service.get_summary(current_user.id)
    return NoteSummaryResponse(
        total=summary.total_count,
        by_type=summary.type_counts,
        pinned=summary.pinned_count,
        archived=summary.archived_count,
    )


@router.get(
    "",
    response_model=NoteListResponse,
    dependencies=[Depends(RequireRead())],
    summary="List Notes",
)
async def list_notes(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    note_type: Optional[str] = Query(None, description="Filter by note type"),
    symbol: Optional[str] = Query(None, description="Filter by symbol"),
    search: Optional[str] = Query(None, description="Search in title/content"),
    pinned_only: bool = Query(False),
    include_archived: bool = Query(False),
    service: NoteService = Depends(get_note_service),
    current_user: User = Depends(get_current_user),
):
    """List user's notes with pagination and filtering."""
    result = await service.list_notes(
        current_user.id,
        note_type=note_type,
        symbol=symbol,
        search=search,
        is_pinned=True if pinned_only else None,
        is_archived=None if include_archived else False,
        page=page,
        page_size=page_size,
        sort_by="created_at",
        sort_order="desc",
    )
    return NoteListResponse(
        items=[_note_to_response(n) for n in result.notes],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
    )


@router.post(
    "",
    response_model=NoteResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(RequireTrade())],
    summary="Create Note",
)
async def create_note(
    body: CreateNoteRequest,
    service: NoteService = Depends(get_note_service),
    current_user: User = Depends(get_current_user),
):
    """Create a new note."""
    note = await service.create_note(
        user_id=current_user.id,
        title=body.title,
        content=body.content,
        note_type=body.note_type,
        symbol=body.symbol,
        order_id=body.order_id,
        trade_id=body.trade_id,
        tags=body.tags,
    )
    return _note_to_response(note)


@router.get(
    "/{note_id}",
    response_model=NoteResponse,
    dependencies=[Depends(RequireRead())],
    summary="Get Note",
)
async def get_note(
    note_id: int,
    service: NoteService = Depends(get_note_service),
    current_user: User = Depends(get_current_user),
):
    """Get a single note by ID."""
    note = await service.get_note(note_id, current_user.id)
    return _note_to_response(note)


@router.put(
    "/{note_id}",
    response_model=NoteResponse,
    dependencies=[Depends(RequireTrade())],
    summary="Update Note",
)
async def update_note(
    note_id: int,
    body: UpdateNoteRequest,
    service: NoteService = Depends(get_note_service),
    current_user: User = Depends(get_current_user),
):
    """Update a note."""
    note = await service.update_note(
        note_id,
        current_user.id,
        title=body.title,
        content=body.content,
        note_type=body.note_type,
        symbol=body.symbol,
        tags=body.tags,
        is_archived=body.is_archived,
    )
    return _note_to_response(note)


@router.delete(
    "/{note_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(RequireTrade())],
    summary="Delete Note",
)
async def delete_note(
    note_id: int,
    service: NoteService = Depends(get_note_service),
    current_user: User = Depends(get_current_user),
):
    """Delete a note."""
    await service.delete_note(note_id, current_user.id)


@router.post(
    "/{note_id}/pin",
    response_model=NoteResponse,
    dependencies=[Depends(RequireTrade())],
    summary="Toggle Pin",
)
async def toggle_pin(
    note_id: int,
    service: NoteService = Depends(get_note_service),
    current_user: User = Depends(get_current_user),
):
    """Toggle the pinned status of a note."""
    note = await service.toggle_pin(note_id, current_user.id)
    return _note_to_response(note)

