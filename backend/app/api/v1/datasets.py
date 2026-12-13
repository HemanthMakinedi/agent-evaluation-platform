"""Benchmark dataset CRUD, upload, versioning, and export endpoints."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.benchmark import BenchmarkDataset
from app.schemas.benchmark import (
    DatasetCreateRequest,
    DatasetDetailResponse,
    DatasetExportResponse,
    DatasetItemResponse,
    DatasetSummaryResponse,
    DatasetUpdateRequest,
    DatasetUploadRequest,
)
from app.services.dataset_service import (
    DatasetNotFoundError,
    DatasetService,
    DatasetVersionConflictError,
    InvalidDatasetPayloadError,
)

router = APIRouter(prefix="/datasets", tags=["Datasets"])


def _to_summary(dataset: BenchmarkDataset) -> DatasetSummaryResponse:
    return DatasetSummaryResponse(
        id=dataset.id,
        dataset_id=dataset.dataset_id,
        dataset_name=dataset.dataset_name,
        dataset_version=dataset.dataset_version,
        description=dataset.description,
        item_count=len(dataset.items),
        created_at=dataset.created_at,
        updated_at=dataset.updated_at,
    )


def _to_detail(dataset: BenchmarkDataset) -> DatasetDetailResponse:
    return DatasetDetailResponse(
        id=dataset.id,
        dataset_id=dataset.dataset_id,
        dataset_name=dataset.dataset_name,
        dataset_version=dataset.dataset_version,
        description=dataset.description,
        item_count=len(dataset.items),
        created_at=dataset.created_at,
        updated_at=dataset.updated_at,
        items=[DatasetItemResponse.model_validate(item) for item in dataset.items],
    )


@router.get("", response_model=List[DatasetSummaryResponse])
async def list_datasets(
    dataset_name: Optional[str] = Query(default=None, max_length=128),
    db: AsyncSession = Depends(get_db),
) -> List[DatasetSummaryResponse]:
    """List benchmark datasets and versions."""
    datasets = await DatasetService().list_datasets(db, dataset_name=dataset_name)
    return [_to_summary(ds) for ds in datasets]


@router.post("", response_model=DatasetDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_dataset(
    payload: DatasetCreateRequest,
    db: AsyncSession = Depends(get_db),
) -> DatasetDetailResponse:
    """Create a new versioned benchmark dataset."""
    try:
        dataset = await DatasetService().create_dataset(db, payload)
    except DatasetVersionConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return _to_detail(dataset)


@router.post("/upload", response_model=DatasetDetailResponse, status_code=status.HTTP_201_CREATED)
async def upload_dataset(
    payload: DatasetUploadRequest,
    db: AsyncSession = Depends(get_db),
) -> DatasetDetailResponse:
    """Upload raw JSON test cases as a new (or auto-bumped) dataset version."""
    try:
        dataset = await DatasetService().upload_dataset(db, payload)
    except InvalidDatasetPayloadError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except DatasetVersionConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return _to_detail(dataset)


@router.get("/{dataset_id}", response_model=DatasetDetailResponse)
async def get_dataset(
    dataset_id: str,
    db: AsyncSession = Depends(get_db),
) -> DatasetDetailResponse:
    """Retrieve dataset metadata and test cases."""
    try:
        dataset = await DatasetService().get_dataset(db, dataset_id)
    except DatasetNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return _to_detail(dataset)


@router.put("/{dataset_id}", response_model=DatasetDetailResponse)
async def update_dataset(
    dataset_id: str,
    payload: DatasetUpdateRequest,
    db: AsyncSession = Depends(get_db),
) -> DatasetDetailResponse:
    """Update a dataset or publish a new immutable dataset version."""
    try:
        dataset = await DatasetService().update_dataset(db, dataset_id, payload)
    except DatasetNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DatasetVersionConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return _to_detail(dataset)


@router.get("/{dataset_id}/export", response_model=DatasetExportResponse)
async def export_dataset(
    dataset_id: str,
    db: AsyncSession = Depends(get_db),
) -> DatasetExportResponse:
    """Export dataset test cases in portable JSON format."""
    try:
        return await DatasetService().export_dataset(db, dataset_id)
    except DatasetNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
