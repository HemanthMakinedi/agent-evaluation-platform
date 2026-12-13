"""Pydantic schemas for Agent Registry and version management."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class AgentCreateRequest(BaseModel):
    """Payload for registering a new agent version."""

    agent_name: str = Field(..., min_length=1, max_length=128)
    agent_version: str = Field(..., min_length=1, max_length=64)
    description: Optional[str] = Field(default=None, max_length=2000)
    release_date: Optional[datetime] = None
    actor: str = Field(default="system", min_length=1, max_length=128)


class AgentResponse(BaseModel):
    """Serialized registered agent version."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    agent_id: str
    agent_name: str
    agent_version: str
    description: Optional[str] = None
    release_date: datetime
    created_at: datetime
    updated_at: datetime


class PaginatedAgentsResponse(BaseModel):
    """Paginated list of registered agent versions."""

    items: List[AgentResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
