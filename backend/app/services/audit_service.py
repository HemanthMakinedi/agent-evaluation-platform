"""Immutable administrative audit trail service."""

import logging
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import sanitize_mapping
from app.models.audit_log import AuditLog

logger = logging.getLogger("app.audit")


class AuditService:
    """Writes and queries append-only audit logs."""

    async def record_change(
        self,
        session: AsyncSession,
        *,
        entity_type: str,
        entity_id: str,
        change_type: str,
        actor: str = "system",
        previous_value: Optional[dict[str, Any]] = None,
        new_value: Optional[dict[str, Any]] = None,
        commit: bool = True,
    ) -> AuditLog:
        """Persist an immutable audit log record with sensitive fields masked."""
        safe_prev = sanitize_mapping(previous_value) if previous_value is not None else None
        safe_new = sanitize_mapping(new_value) if new_value is not None else None

        entry = AuditLog(
            entity_type=entity_type,
            entity_id=entity_id,
            change_type=change_type,
            actor=actor,
            previous_value=safe_prev,
            new_value=safe_new,
        )
        session.add(entry)
        if commit:
            await session.commit()
            await session.refresh(entry)
        else:
            await session.flush()

        logger.info(
            "Audit event recorded",
            extra={
                "entity_type": entity_type,
                "entity_id": entity_id,
                "change_type": change_type,
                "actor": actor,
            },
        )
        return entry

    async def list_audit_logs(
        self,
        session: AsyncSession,
        *,
        entity_type: Optional[str] = None,
        entity_id: Optional[str] = None,
        change_type: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[AuditLog], int]:
        """Search and paginate immutable audit logs."""
        conditions = []
        if entity_type:
            conditions.append(AuditLog.entity_type == entity_type)
        if entity_id:
            conditions.append(AuditLog.entity_id == entity_id)
        if change_type:
            conditions.append(AuditLog.change_type == change_type)

        count_stmt = select(func.count(AuditLog.id))
        if conditions:
            count_stmt = count_stmt.where(*conditions)
        total = int((await session.scalar(count_stmt)) or 0)

        offset = (page - 1) * page_size
        stmt = (
            select(AuditLog)
            .where(*conditions)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .offset(offset)
            .limit(page_size)
        )
        items = list((await session.scalars(stmt)).all())
        return items, total
