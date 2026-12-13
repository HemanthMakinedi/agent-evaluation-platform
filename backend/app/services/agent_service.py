"""Agent Registry and Version Management service."""

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utc_now
from app.models.agent import Agent
from app.services.audit_service import AuditService


class AgentAlreadyExistsError(Exception):
    """Raised when registering a duplicate (agent_name, agent_version) pair."""


class AgentNotFoundError(Exception):
    """Raised when an agent or agent version cannot be located."""


class AgentRegistryService:
    """Manages versioned AI agent registrations and lookups."""

    def __init__(self, audit_service: Optional[AuditService] = None) -> None:
        self._audit = audit_service or AuditService()

    async def register_agent(
        self,
        session: AsyncSession,
        *,
        agent_name: str,
        agent_version: str,
        description: Optional[str] = None,
        release_date: Optional[datetime] = None,
        actor: str = "system",
    ) -> Agent:
        """Register a new agent version and record an immutable audit trail entry."""
        existing = await session.scalar(
            select(Agent).where(
                Agent.agent_name == agent_name,
                Agent.agent_version == agent_version,
            )
        )
        if existing is not None:
            raise AgentAlreadyExistsError(
                f"Agent '{agent_name}' version '{agent_version}' is already registered."
            )

        agent = Agent(
            agent_id=str(uuid.uuid4()),
            agent_name=agent_name.strip(),
            agent_version=agent_version.strip(),
            description=description,
            release_date=release_date or utc_now(),
        )
        session.add(agent)
        await session.flush()

        await self._audit.record_change(
            session,
            entity_type="agent",
            entity_id=agent.agent_id,
            change_type="create",
            actor=actor,
            previous_value=None,
            new_value={
                "agent_id": agent.agent_id,
                "agent_name": agent.agent_name,
                "agent_version": agent.agent_version,
                "release_date": agent.release_date.isoformat(),
            },
            commit=False,
        )

        await session.commit()
        await session.refresh(agent)
        return agent

    async def get_by_agent_id(self, session: AsyncSession, agent_id: str) -> Agent:
        """Fetch an agent by its external UUID agent_id."""
        agent = await session.scalar(select(Agent).where(Agent.agent_id == agent_id))
        if agent is None:
            raise AgentNotFoundError(f"Agent '{agent_id}' not found.")
        return agent

    async def get_by_name_and_version(
        self,
        session: AsyncSession,
        agent_name: str,
        agent_version: str,
    ) -> Agent:
        """Fetch an agent by (agent_name, agent_version)."""
        agent = await session.scalar(
            select(Agent).where(
                Agent.agent_name == agent_name,
                Agent.agent_version == agent_version,
            )
        )
        if agent is None:
            raise AgentNotFoundError(
                f"Agent '{agent_name}' version '{agent_version}' not found."
            )
        return agent

    async def list_agents(
        self,
        session: AsyncSession,
        *,
        agent_name: Optional[str] = None,
        agent_version: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[Agent], int]:
        """List registered agents with optional name/version filters and pagination."""
        conditions = []
        if agent_name:
            conditions.append(Agent.agent_name == agent_name)
        if agent_version:
            conditions.append(Agent.agent_version == agent_version)

        count_stmt = select(func.count(Agent.id))
        if conditions:
            count_stmt = count_stmt.where(*conditions)
        total = int((await session.scalar(count_stmt)) or 0)

        offset = (page - 1) * page_size
        stmt = (
            select(Agent)
            .where(*conditions)
            .order_by(Agent.agent_name.asc(), Agent.release_date.desc(), Agent.id.desc())
            .offset(offset)
            .limit(page_size)
        )
        items = list((await session.scalars(stmt)).all())
        return items, total
