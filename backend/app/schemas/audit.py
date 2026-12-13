"""Pydantic schemas for immutable administrative audit logs."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict


class AuditLogItem(BaseModel):
    """Serialized audit log record."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    entity_type: str
    entity_id: str
    change_type: str
    actor: str
    previous_value: Optional[Dict[str, Any]] = None
    new_value: Optional[Dict[str, Any]] = None
    created_at: datetime


class PaginatedAuditLogsResponse(BaseModel):
    """Paginated list of audit log records."""

    items: List[AuditLogItem]
    total: int
    page: int
    page_size: int
    total_pages: int
