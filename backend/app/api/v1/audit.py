"""Read-only administrative audit log endpoints."""

import math
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.schemas.audit import AuditLogItem, PaginatedAuditLogsResponse
from app.services.audit_service import AuditService

router = APIRouter(prefix="/audit-logs", tags=["Audit Trail"])


def get_audit_service() -> AuditService:
    """Dependency returning AuditService."""
    return AuditService()


@router.get("", response_model=PaginatedAuditLogsResponse)
async def list_audit_logs(
    entity_type: Optional[str] = Query(default=None, max_length=64),
    entity_id: Optional[str] = Query(default=None, max_length=128),
    change_type: Optional[str] = Query(default=None, max_length=32),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    service: AuditService = Depends(get_audit_service),
) -> PaginatedAuditLogsResponse:
    """List immutable audit log records."""
    items, total = await service.list_audit_logs(
        db,
        entity_type=entity_type,
        entity_id=entity_id,
        change_type=change_type,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0
    return PaginatedAuditLogsResponse(
        items=[AuditLogItem.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )
