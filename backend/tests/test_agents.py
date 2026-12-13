"""Tests for Phase 3 Agent Registry, version tracking, and audit trail integration."""

import httpx


async def test_register_and_list_agent_versions_with_audit_trail(
    client: httpx.AsyncClient,
) -> None:
    v1 = await client.post(
        "/api/v1/agents",
        json={
            "agent_name": "weather-agent",
            "agent_version": "v1",
            "description": "Baseline weather agent",
            "actor": "ml-engineer",
        },
    )
    v2 = await client.post(
        "/api/v1/agents",
        json={
            "agent_name": "weather-agent",
            "agent_version": "v2",
            "description": "Improved tool argument extraction",
            "actor": "ml-engineer",
        },
    )
    other = await client.post(
        "/api/v1/agents",
        json={
            "agent_name": "finance-agent",
            "agent_version": "v1",
            "description": "Portfolio lookup agent",
        },
    )
    assert v1.status_code == 201
    assert v2.status_code == 201
    assert other.status_code == 201

    v1_id = v1.json()["agent_id"]
    fetched = await client.get(f"/api/v1/agents/{v1_id}")
    assert fetched.status_code == 200
    assert fetched.json()["agent_name"] == "weather-agent"
    assert fetched.json()["agent_version"] == "v1"

    filtered = await client.get("/api/v1/agents", params={"agent_name": "weather-agent"})
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 2

    audits = await client.get(
        "/api/v1/audit-logs",
        params={"entity_type": "agent", "entity_id": v1_id},
    )
    assert audits.status_code == 200
    assert audits.json()["total"] == 1
    assert audits.json()["items"][0]["change_type"] == "create"
    assert audits.json()["items"][0]["actor"] == "ml-engineer"


async def test_duplicate_agent_version_returns_409_and_missing_returns_404(
    client: httpx.AsyncClient,
) -> None:
    resp = await client.post(
        "/api/v1/agents",
        json={"agent_name": "planner-agent", "agent_version": "v1"},
    )
    assert resp.status_code == 201

    dup = await client.post(
        "/api/v1/agents",
        json={"agent_name": "planner-agent", "agent_version": "v1"},
    )
    assert dup.status_code == 409

    missing = await client.get("/api/v1/agents/does-not-exist")
    assert missing.status_code == 404
