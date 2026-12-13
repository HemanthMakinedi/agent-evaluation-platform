"""Agent Registry and version management endpoints."""

import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.schemas.agent import (
    AgentCreateRequest,
    AgentResponse,
    PaginatedAgentsResponse,
)
from app.services.agent_service import (
    AgentAlreadyExistsError,
    AgentNotFoundError,
    AgentRegistryService,
)

router = APIRouter(prefix="/agents", tags=["Agents"])


def get_agent_service() -> AgentRegistryService:
    """Dependency returning AgentRegistryService."""
    return AgentRegistryService()


@router.get("", response_model=PaginatedAgentsResponse)
async def list_agents(
    agent_name: Optional[str] = Query(default=None, max_length=128),
    agent_version: Optional[str] = Query(default=None, max_length=64),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    service: AgentRegistryService = Depends(get_agent_service),
) -> PaginatedAgentsResponse:
    """List registered AI agent versions."""
    items, total = await service.list_agents(
        db,
        agent_name=agent_name,
        agent_version=agent_version,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0
    return PaginatedAgentsResponse(
        items=[AgentResponse.model_validate(a) for a in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post("", response_model=AgentResponse, status_code=status.HTTP_201_CREATED)
async def register_agent(
    payload: AgentCreateRequest,
    db: AsyncSession = Depends(get_db),
    service: AgentRegistryService = Depends(get_agent_service),
) -> AgentResponse:
    """Register a new AI agent version (e.g. v1, v2, v3)."""
    try:
        agent = await service.register_agent(
            db,
            agent_name=payload.agent_name,
            agent_version=payload.agent_version,
            description=payload.description,
            release_date=payload.release_date,
            actor=payload.actor,
        )
    except AgentAlreadyExistsError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return AgentResponse.model_validate(agent)


@router.get("/{agent_id}", response_model=AgentResponse)
async def get_agent(
    agent_id: str,
    db: AsyncSession = Depends(get_db),
    service: AgentRegistryService = Depends(get_agent_service),
) -> AgentResponse:
    """Retrieve a registered agent version by agent_id."""
    try:
        agent = await service.get_by_agent_id(db, agent_id)
    except AgentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return AgentResponse.model_validate(agent)
