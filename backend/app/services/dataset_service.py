"""Benchmark dataset management, upload, export, and versioning service."""

import re
import uuid
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import sanitize_mapping
from app.db.base import utc_now
from app.models.benchmark import BenchmarkDataset, BenchmarkDatasetItem
from app.schemas.benchmark import (
    DatasetCreateRequest,
    DatasetExportResponse,
    DatasetItemInput,
    DatasetUpdateRequest,
    DatasetUploadRequest,
)
from app.services.audit_service import AuditService


class DatasetNotFoundError(Exception):
    """Raised when a benchmark dataset cannot be located."""


class DatasetVersionConflictError(Exception):
    """Raised when a dataset name + version combination already exists."""


class InvalidDatasetPayloadError(Exception):
    """Raised when uploaded dataset JSON cases are malformed."""


def _bump_semver(version: str) -> str:
    match = re.match(r"^v?(\d+)\.(\d+)\.(\d+)$", version.strip())
    if match:
        prefix = "v" if version.strip().startswith("v") else ""
        major, minor, patch = int(match.group(1)), int(match.group(2)), int(match.group(3))
        return f"{prefix}{major}.{minor}.{patch + 1}"
    return f"{version}.1"


def _normalize_uploaded_cases(cases: list[dict[str, Any]]) -> list[DatasetItemInput]:
    items: list[DatasetItemInput] = []
    for idx, raw in enumerate(cases):
        task = raw.get("task") or raw.get("prompt") or raw.get("input")
        if not isinstance(task, str) or not task.strip():
            raise InvalidDatasetPayloadError(
                f"Dataset case at index {idx} is missing a non-empty 'task' string."
            )
        contexts = raw.get("reference_contexts")
        if contexts is None:
            contexts = raw.get("contexts")
        items.append(
            DatasetItemInput(
                task=task.strip(),
                expected_intent=raw.get("expected_intent"),
                expected_tool=raw.get("expected_tool"),
                expected_arguments=raw.get("expected_arguments"),
                expected_answer=raw.get("expected_answer"),
                expected_outcome=raw.get("expected_outcome"),
                reference_contexts=list(contexts) if contexts is not None else None,
            )
        )
    return items


class DatasetService:
    """Manages benchmark datasets, test cases, exports, and immutable versioning."""

    def __init__(self, audit_service: Optional[AuditService] = None) -> None:
        self._audit = audit_service or AuditService()

    async def create_dataset(
        self,
        session: AsyncSession,
        payload: DatasetCreateRequest,
    ) -> BenchmarkDataset:
        """Register a versioned benchmark dataset with initial items."""
        existing = await session.scalar(
            select(BenchmarkDataset).where(
                BenchmarkDataset.dataset_name == payload.dataset_name,
                BenchmarkDataset.dataset_version == payload.dataset_version,
            )
        )
        if existing is not None:
            raise DatasetVersionConflictError(
                f"Dataset '{payload.dataset_name}' version '{payload.dataset_version}' already exists."
            )

        dataset = BenchmarkDataset(
            dataset_id=str(uuid.uuid4()),
            dataset_name=payload.dataset_name,
            dataset_version=payload.dataset_version,
            description=payload.description,
        )
        session.add(dataset)
        await session.flush()

        for item in payload.items:
            session.add(self._build_item(dataset.id, item))

        await self._audit.record_change(
            session,
            entity_type="benchmark_dataset",
            entity_id=dataset.dataset_id,
            change_type="dataset_created",
            actor=payload.actor,
            new_value={
                "dataset_name": dataset.dataset_name,
                "dataset_version": dataset.dataset_version,
                "item_count": len(payload.items),
            },
            commit=False,
        )
        await session.commit()
        return await self.get_dataset(session, dataset.dataset_id)

    async def upload_dataset(
        self,
        session: AsyncSession,
        payload: DatasetUploadRequest,
    ) -> BenchmarkDataset:
        """Upload JSON test cases and create a new (or auto-incremented) dataset version."""
        items = _normalize_uploaded_cases(payload.cases)
        version = payload.dataset_version
        if not version:
            latest = await session.scalar(
                select(BenchmarkDataset)
                .where(BenchmarkDataset.dataset_name == payload.dataset_name)
                .order_by(BenchmarkDataset.created_at.desc(), BenchmarkDataset.id.desc())
            )
            version = _bump_semver(latest.dataset_version) if latest else "1.0.0"

        created = await self.create_dataset(
            session,
            DatasetCreateRequest(
                dataset_name=payload.dataset_name,
                dataset_version=version,
                description=payload.description,
                items=items,
                actor=payload.actor,
            ),
        )
        await self._audit.record_change(
            session,
            entity_type="benchmark_dataset",
            entity_id=created.dataset_id,
            change_type="dataset_uploaded",
            actor=payload.actor,
            new_value={
                "dataset_name": created.dataset_name,
                "dataset_version": created.dataset_version,
                "uploaded_items": len(items),
            },
            commit=True,
        )
        return await self.get_dataset(session, created.dataset_id)

    async def update_dataset(
        self,
        session: AsyncSession,
        dataset_id: str,
        payload: DatasetUpdateRequest,
    ) -> BenchmarkDataset:
        """Update dataset metadata/items in place or publish a new version when version changes."""
        current = await self.get_dataset(session, dataset_id)

        if payload.dataset_version and payload.dataset_version != current.dataset_version:
            cloned_items = (
                payload.items
                if payload.items is not None
                else [
                    DatasetItemInput(
                        task=item.task,
                        expected_intent=item.expected_intent,
                        expected_tool=item.expected_tool,
                        expected_arguments=item.expected_arguments,
                        expected_answer=item.expected_answer,
                        expected_outcome=item.expected_outcome,
                        reference_contexts=item.reference_contexts,
                    )
                    for item in current.items
                ]
            )
            return await self.create_dataset(
                session,
                DatasetCreateRequest(
                    dataset_name=current.dataset_name,
                    dataset_version=payload.dataset_version,
                    description=(
                        payload.description
                        if payload.description is not None
                        else current.description
                    ),
                    items=cloned_items,
                    actor=payload.actor,
                ),
            )

        prev_snapshot = {
            "description": current.description,
            "item_count": len(current.items),
        }
        if payload.description is not None:
            current.description = payload.description
        if payload.items is not None:
            current.items.clear()
            await session.flush()
            for item in payload.items:
                current.items.append(self._build_item(current.id, item))

        await self._audit.record_change(
            session,
            entity_type="benchmark_dataset",
            entity_id=current.dataset_id,
            change_type="dataset_updated",
            actor=payload.actor,
            previous_value=prev_snapshot,
            new_value={
                "description": current.description,
                "item_count": len(payload.items) if payload.items is not None else len(current.items),
            },
            commit=False,
        )
        await session.commit()
        return await self.get_dataset(session, current.dataset_id)

    async def list_datasets(
        self,
        session: AsyncSession,
        *,
        dataset_name: Optional[str] = None,
    ) -> list[BenchmarkDataset]:
        """List registered dataset versions newest-first."""
        stmt = select(BenchmarkDataset).options(selectinload(BenchmarkDataset.items))
        if dataset_name:
            stmt = stmt.where(BenchmarkDataset.dataset_name == dataset_name)
        stmt = stmt.order_by(BenchmarkDataset.created_at.desc(), BenchmarkDataset.id.desc())
        return list((await session.scalars(stmt.execution_options(populate_existing=True))).all())

    async def get_dataset(
        self,
        session: AsyncSession,
        dataset_id: str,
    ) -> BenchmarkDataset:
        """Retrieve a dataset version and all items by public dataset_id."""
        stmt = (
            select(BenchmarkDataset)
            .options(selectinload(BenchmarkDataset.items))
            .where(BenchmarkDataset.dataset_id == dataset_id)
            .execution_options(populate_existing=True)
        )
        dataset = await session.scalar(stmt)
        if dataset is None:
            raise DatasetNotFoundError(f"Dataset '{dataset_id}' not found.")
        return dataset

    async def export_dataset(
        self,
        session: AsyncSession,
        dataset_id: str,
    ) -> DatasetExportResponse:
        """Export a dataset version as a portable JSON bundle."""
        dataset = await self.get_dataset(session, dataset_id)
        return DatasetExportResponse(
            dataset_id=dataset.dataset_id,
            dataset_name=dataset.dataset_name,
            dataset_version=dataset.dataset_version,
            description=dataset.description,
            exported_at=utc_now(),
            items=[
                DatasetItemInput(
                    task=item.task,
                    expected_intent=item.expected_intent,
                    expected_tool=item.expected_tool,
                    expected_arguments=item.expected_arguments,
                    expected_answer=item.expected_answer,
                    expected_outcome=item.expected_outcome,
                    reference_contexts=item.reference_contexts,
                )
                for item in dataset.items
            ],
        )

    @staticmethod
    def _build_item(dataset_db_id: int, item: DatasetItemInput) -> BenchmarkDatasetItem:
        return BenchmarkDatasetItem(
            item_id=str(uuid.uuid4()),
            dataset_id=dataset_db_id,
            task=item.task,
            expected_intent=item.expected_intent,
            expected_tool=item.expected_tool,
            expected_arguments=(
                sanitize_mapping(item.expected_arguments)
                if item.expected_arguments is not None
                else None
            ),
            expected_answer=item.expected_answer,
            expected_outcome=item.expected_outcome,
            reference_contexts=item.reference_contexts,
        )
