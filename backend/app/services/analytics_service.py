"""Database-backed Analytics, Leaderboard, Version Comparison, and Snapshot service."""

import json
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Literal, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.base import utc_now
from app.models.agent import Agent
from app.models.agent_run import AgentRun
from app.models.analytics_snapshot import AnalyticsSnapshot
from app.models.benchmark import BenchmarkDataset, BenchmarkDatasetItem
from app.models.evaluation import Evaluation, HallucinationFinding
from app.models.evaluation_config import EvaluationConfig
from app.models.human_review import HumanReview
from app.models.tool_call import ToolCall
from app.services.audit_service import AuditService


class AnalyticsScopeNotFoundError(Exception):
    """Raised when comparing or snapshotting a nonexistent agent/dataset."""


class AnalyticsService:
    """Computes evaluation observability, tool/hallucination analytics, leaderboards, and snapshots."""

    def __init__(self, audit_service: Optional[AuditService] = None) -> None:
        self._audit = audit_service or AuditService()

    async def _load_weights(self, session: AsyncSession) -> dict[str, dict[str, float]]:
        configs = (await session.scalars(select(EvaluationConfig))).all()
        weights: dict[str, dict[str, float]] = {}
        for cfg in configs:
            raw = cfg.metric_weights or {}
            weights[cfg.evaluator_type] = {
                str(k): float(v) for k, v in raw.items() if isinstance(v, (int, float)) and v >= 0
            }
        return weights

    @staticmethod
    def compute_weighted_average(
        evaluations: list[Evaluation],
        weights_map: dict[str, dict[str, float]],
    ) -> tuple[Optional[float], Optional[float]]:
        """Return (weighted_average_score, unweighted_average_score) from Evaluation records."""
        numeric = [ev for ev in evaluations if ev.score is not None]
        if not numeric:
            return None, None

        unweighted = round(sum(float(ev.score) for ev in numeric) / len(numeric), 4)

        weighted_sum = 0.0
        total_weight = 0.0
        for ev in numeric:
            eval_weights = weights_map.get(ev.evaluator_type, {})
            w = eval_weights.get(ev.metric_name, 1.0)
            weighted_sum += float(ev.score) * w
            total_weight += w

        if total_weight <= 0:
            return unweighted, unweighted
        return round(weighted_sum / total_weight, 4), unweighted

    async def _fetch_runs(
        self,
        session: AsyncSession,
        *,
        agent_name: Optional[str] = None,
        agent_version: Optional[str] = None,
        dataset_id: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> list[AgentRun]:
        stmt = select(AgentRun).options(
            selectinload(AgentRun.agent),
            selectinload(AgentRun.dataset_item).selectinload(BenchmarkDatasetItem.dataset),
            selectinload(AgentRun.evaluations).selectinload(Evaluation.human_reviews),
            selectinload(AgentRun.tool_calls),
            selectinload(AgentRun.hallucination_findings),
            selectinload(AgentRun.human_reviews),
        )
        if agent_name or agent_version:
            stmt = stmt.join(Agent, AgentRun.agent_id == Agent.id)
            if agent_name:
                stmt = stmt.where(Agent.agent_name == agent_name)
            if agent_version:
                stmt = stmt.where(Agent.agent_version == agent_version)
        if dataset_id:
            stmt = stmt.join(
                BenchmarkDatasetItem,
                AgentRun.dataset_item_id == BenchmarkDatasetItem.id,
            ).join(
                BenchmarkDataset,
                BenchmarkDatasetItem.dataset_id == BenchmarkDataset.id,
            ).where(BenchmarkDataset.dataset_id == dataset_id)
        if start_date:
            stmt = stmt.where(AgentRun.created_at >= start_date)
        if end_date:
            stmt = stmt.where(AgentRun.created_at <= end_date)

        stmt = stmt.order_by(AgentRun.created_at.asc())
        return list((await session.scalars(stmt)).all())

    async def get_overview_metrics(
        self,
        session: AsyncSession,
        *,
        agent_name: Optional[str] = None,
        agent_version: Optional[str] = None,
        dataset_id: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> dict[str, Any]:
        """Compute overview, evaluator observability, review comparison, and trend metrics."""
        runs = await self._fetch_runs(
            session,
            agent_name=agent_name,
            agent_version=agent_version,
            dataset_id=dataset_id,
            start_date=start_date,
            end_date=end_date,
        )
        weights_map = await self._load_weights(session)

        all_evals = [ev for r in runs for ev in r.evaluations]
        all_reviews = [rev for r in runs for rev in r.human_reviews]
        all_findings = [f for r in runs for f in r.hallucination_findings]

        total_runs = len(runs)
        completed_runs = sum(1 for r in runs if r.status == "completed")
        failed_runs = sum(1 for r in runs if r.status == "failed")
        completion_rate = round((completed_runs / total_runs) * 100.0, 2) if total_runs else 0.0
        avg_run_latency = (
            round(sum(float(r.total_latency_ms) for r in runs) / total_runs, 3)
            if total_runs
            else 0.0
        )

        eval_count = len(all_evals)
        successful_evals = sum(1 for e in all_evals if e.status in {"pass", "partial"})
        failed_evals = sum(1 for e in all_evals if e.status == "fail")
        error_evals = sum(1 for e in all_evals if e.status == "error")
        timeout_evals = sum(
            1 for e in all_evals if bool((e.extra_metadata or {}).get("timeout"))
        )
        pass_evals = sum(1 for e in all_evals if e.status == "pass")
        pass_rate = round((pass_evals / eval_count) * 100.0, 2) if eval_count else 0.0
        avg_eval_duration = (
            round(sum(float(e.execution_time_ms) for e in all_evals) / eval_count, 3)
            if eval_count
            else 0.0
        )

        weighted_avg, unweighted_avg = self.compute_weighted_average(all_evals, weights_map)

        # Tool & Hallucination summary for overview KPI cards
        tool_evals = [e.score for e in all_evals if e.metric_name == "tool_selection" and e.score is not None]
        tool_accuracy = (
            round((sum(tool_evals) / len(tool_evals)) * 100.0, 2) if tool_evals else 0.0
        )
        runs_with_hallucinations = len({f.run_id for f in all_findings})
        hallucination_rate = (
            round((runs_with_hallucinations / total_runs) * 100.0, 2) if total_runs else 0.0
        )

        # Per-evaluator observability breakdown
        eval_groups: dict[str, list[Evaluation]] = defaultdict(list)
        for ev in all_evals:
            eval_groups[ev.evaluator_type].append(ev)

        evaluator_latency = []
        for ev_type, items in sorted(eval_groups.items()):
            latencies = [float(i.execution_time_ms) for i in items]
            evaluator_latency.append(
                {
                    "evaluator_type": ev_type,
                    "evaluation_count": len(items),
                    "avg_latency_ms": round(sum(latencies) / len(latencies), 3),
                    "max_latency_ms": round(max(latencies), 3),
                    "failures": sum(1 for i in items if i.status == "error"),
                    "timeouts": sum(
                        1 for i in items if bool((i.extra_metadata or {}).get("timeout"))
                    ),
                }
            )

        # Automated vs Human Review separation
        correct_cnt = sum(1 for rev in all_reviews if rev.review_status == "Correct")
        incorrect_cnt = sum(1 for rev in all_reviews if rev.review_status == "Incorrect")
        needs_review_cnt = sum(1 for rev in all_reviews if rev.review_status == "Needs Review")
        override_cnt = sum(1 for rev in all_reviews if rev.human_score is not None)
        decided = correct_cnt + incorrect_cnt
        agreement_rate = round((correct_cnt / decided) * 100.0, 2) if decided > 0 else None

        # Usage metrics: evaluations per day / agent / dataset
        evals_per_day_map: dict[str, list[Evaluation]] = defaultdict(list)
        evals_per_agent_map: dict[str, int] = defaultdict(int)
        evals_per_dataset_map: dict[str, int] = defaultdict(int)
        daily_runs_map: dict[str, list[AgentRun]] = defaultdict(list)

        for r in runs:
            dt = (
                r.created_at.replace(tzinfo=timezone.utc)
                if r.created_at.tzinfo is None
                else r.created_at.astimezone(timezone.utc)
            )
            day_key = dt.strftime("%Y-%m-%d")
            daily_runs_map[day_key].append(r)

            agent_key = f"{r.agent.agent_name}:{r.agent.agent_version}"
            evals_per_agent_map[agent_key] += len(r.evaluations)

            if r.dataset_item and r.dataset_item.dataset:
                ds_key = f"{r.dataset_item.dataset.dataset_name}:{r.dataset_item.dataset.dataset_version}"
                evals_per_dataset_map[ds_key] += len(r.evaluations)

            for ev in r.evaluations:
                ev_dt = (
                    ev.created_at.replace(tzinfo=timezone.utc)
                    if ev.created_at.tzinfo is None
                    else ev.created_at.astimezone(timezone.utc)
                )
                evals_per_day_map[ev_dt.strftime("%Y-%m-%d")].append(ev)

        evaluation_trends = []
        all_days = sorted(set(daily_runs_map.keys()) | set(evals_per_day_map.keys()))
        for day in all_days:
            day_evals = evals_per_day_map.get(day, [])
            day_runs = daily_runs_map.get(day, [])
            day_weighted, _ = self.compute_weighted_average(day_evals, weights_map)
            day_pass = sum(1 for e in day_evals if e.status == "pass")
            day_hall = sum(len(r.hallucination_findings) for r in day_runs)
            evaluation_trends.append(
                {
                    "date": day,
                    "total_runs": len(day_runs),
                    "total_evaluations": len(day_evals),
                    "average_score": day_weighted,
                    "pass_rate_percent": (
                        round((day_pass / len(day_evals)) * 100.0, 2) if day_evals else 0.0
                    ),
                    "hallucination_count": day_hall,
                }
            )

        return {
            "total_runs": total_runs,
            "completed_runs": completed_runs,
            "failed_runs": failed_runs,
            "completion_rate_percent": completion_rate,
            "average_run_latency_ms": avg_run_latency,
            "evaluation_count": eval_count,
            "successful_evaluations": successful_evals,
            "failed_evaluations": failed_evals,
            "error_evaluations": error_evals,
            "evaluation_failures": error_evals + failed_evals,
            "evaluation_timeouts": timeout_evals,
            "average_score": weighted_avg,
            "unweighted_average_score": unweighted_avg,
            "pass_rate_percent": pass_rate,
            "tool_accuracy_percent": tool_accuracy,
            "hallucination_rate_percent": hallucination_rate,
            "average_evaluation_duration_ms": avg_eval_duration,
            "evaluator_latency": evaluator_latency,
            "evaluations_per_day": {k: len(v) for k, v in sorted(evals_per_day_map.items())},
            "evaluations_per_agent": dict(sorted(evals_per_agent_map.items())),
            "evaluations_per_dataset": dict(sorted(evals_per_dataset_map.items())),
            "automated_reviews": eval_count,
            "human_reviews": {
                "total": len(all_reviews),
                "correct": correct_cnt,
                "incorrect": incorrect_cnt,
                "needs_review": needs_review_cnt,
                "overrides": override_cnt,
                "agreement_rate_percent": agreement_rate,
            },
            "evaluation_trends": evaluation_trends,
        }

    async def get_tool_metrics(
        self,
        session: AsyncSession,
        *,
        agent_name: Optional[str] = None,
        agent_version: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> dict[str, Any]:
        """Compute tool selection, argument, execution, latency, and retry metrics."""
        runs = await self._fetch_runs(
            session,
            agent_name=agent_name,
            agent_version=agent_version,
            start_date=start_date,
            end_date=end_date,
        )
        tool_calls = [tc for r in runs for tc in r.tool_calls]
        evals = [ev for r in runs for ev in r.evaluations]

        total_calls = len(tool_calls)
        ok_calls = sum(1 for t in tool_calls if t.status in {"success", "retry_recovered"})
        failed_calls = sum(1 for t in tool_calls if t.status == "failure")
        timeout_calls = sum(1 for t in tool_calls if t.status == "timeout")
        rate_limit_calls = sum(1 for t in tool_calls if t.status == "rate_limit")
        retry_recovered_calls = sum(1 for t in tool_calls if t.status == "retry_recovered")

        availability = round((ok_calls / total_calls) * 100.0, 2) if total_calls else None
        avg_latency = (
            round(sum(float(t.latency_ms) for t in tool_calls) / total_calls, 3)
            if total_calls
            else 0.0
        )

        sel_scores = [e.score for e in evals if e.metric_name == "tool_selection" and e.score is not None]
        arg_scores = [e.score for e in evals if e.metric_name == "tool_argument_match" and e.score is not None]
        retry_scores = [e.score for e in evals if e.metric_name == "retry_effectiveness" and e.score is not None]

        retried_runs = [r for r in runs if r.retry_count > 0]
        total_retries = sum(int(r.retry_count) for r in runs)
        retry_successes = sum(
            1
            for r in retried_runs
            if r.retry_succeeded is True or (r.retry_succeeded is None and r.status == "completed")
        )
        retry_success_rate = (
            round((retry_successes / len(retried_runs)) * 100.0, 2) if retried_runs else None
        )

        grouped: dict[str, list[ToolCall]] = defaultdict(list)
        for tc in tool_calls:
            grouped[tc.tool_name].append(tc)

        by_tool = []
        for tool_name, items in sorted(grouped.items()):
            cnt = len(items)
            ok = sum(1 for i in items if i.status in {"success", "retry_recovered"})
            errs = cnt - ok
            by_tool.append(
                {
                    "tool_name": tool_name,
                    "total_calls": cnt,
                    "successful_calls": ok,
                    "error_count": errs,
                    "success_rate_percent": round((ok / cnt) * 100.0, 2),
                    "avg_latency_ms": round(sum(float(i.latency_ms) for i in items) / cnt, 3),
                }
            )

        return {
            "total_tool_calls": total_calls,
            "successful_tool_calls": ok_calls,
            "failed_tool_calls": failed_calls,
            "timeout_count": timeout_calls,
            "rate_limit_count": rate_limit_calls,
            "retry_recovered_count": retry_recovered_calls,
            "tool_availability_percent": availability,
            "avg_tool_latency_ms": avg_latency,
            "tool_selection_accuracy_percent": (
                round((sum(sel_scores) / len(sel_scores)) * 100.0, 2) if sel_scores else 0.0
            ),
            "tool_argument_accuracy_percent": (
                round((sum(arg_scores) / len(arg_scores)) * 100.0, 2) if arg_scores else 0.0
            ),
            "total_retries": total_retries,
            "retried_runs": len(retried_runs),
            "retry_success_rate_percent": retry_success_rate,
            "retry_effectiveness_score": (
                round(sum(retry_scores) / len(retry_scores), 4) if retry_scores else None
            ),
            "by_tool": by_tool,
        }

    async def get_hallucination_metrics(
        self,
        session: AsyncSession,
        *,
        agent_name: Optional[str] = None,
        agent_version: Optional[str] = None,
        dataset_id: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> dict[str, Any]:
        """Compute hallucination rates, categories, severities, and per-agent/dataset trends."""
        runs = await self._fetch_runs(
            session,
            agent_name=agent_name,
            agent_version=agent_version,
            dataset_id=dataset_id,
            start_date=start_date,
            end_date=end_date,
        )
        findings: list[HallucinationFinding] = [f for r in runs for f in r.hallucination_findings]
        total_runs = len(runs)
        runs_with_hall = len({f.run_id for f in findings})
        hall_rate = round((runs_with_hall / total_runs) * 100.0, 2) if total_runs else 0.0

        by_category: dict[str, int] = defaultdict(int)
        by_severity: dict[str, int] = defaultdict(int)
        per_agent: dict[str, int] = defaultdict(int)
        per_dataset: dict[str, int] = defaultdict(int)
        daily_runs: dict[str, set[int]] = defaultdict(set)
        daily_hall_runs: dict[str, set[int]] = defaultdict(set)
        daily_findings: dict[str, int] = defaultdict(int)

        for r in runs:
            dt = (
                r.created_at.replace(tzinfo=timezone.utc)
                if r.created_at.tzinfo is None
                else r.created_at.astimezone(timezone.utc)
            )
            day = dt.strftime("%Y-%m-%d")
            daily_runs[day].add(r.id)

            if r.hallucination_findings:
                daily_hall_runs[day].add(r.id)
                agent_key = f"{r.agent.agent_name}:{r.agent.agent_version}"
                per_agent[agent_key] += len(r.hallucination_findings)
                if r.dataset_item and r.dataset_item.dataset:
                    ds_key = f"{r.dataset_item.dataset.dataset_name}:{r.dataset_item.dataset.dataset_version}"
                    per_dataset[ds_key] += len(r.hallucination_findings)

            for f in r.hallucination_findings:
                by_category[f.category] += 1
                by_severity[f.severity] += 1
                daily_findings[day] += 1

        trend = []
        for day in sorted(daily_runs.keys()):
            r_cnt = len(daily_runs[day])
            h_runs = len(daily_hall_runs.get(day, set()))
            trend.append(
                {
                    "date": day,
                    "findings": daily_findings.get(day, 0),
                    "hallucination_rate_percent": round((h_runs / r_cnt) * 100.0, 2) if r_cnt else 0.0,
                }
            )

        return {
            "total_findings": len(findings),
            "runs_with_hallucinations": runs_with_hall,
            "total_runs": total_runs,
            "hallucination_rate_percent": hall_rate,
            "by_category": dict(sorted(by_category.items())),
            "by_severity": dict(sorted(by_severity.items())),
            "hallucinations_per_agent": dict(sorted(per_agent.items())),
            "hallucinations_per_dataset": dict(sorted(per_dataset.items())),
            "hallucination_trend": trend,
        }

    async def get_leaderboard(
        self,
        session: AsyncSession,
        *,
        agent_name: Optional[str] = None,
        agent_version: Optional[str] = None,
        dataset_id: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> list[dict[str, Any]]:
        """Rank agents and versions using configured weighted evaluation scores."""
        runs = await self._fetch_runs(
            session,
            agent_name=agent_name,
            agent_version=agent_version,
            dataset_id=dataset_id,
            start_date=start_date,
            end_date=end_date,
        )
        weights_map = await self._load_weights(session)

        agent_stmt = select(Agent)
        if agent_name:
            agent_stmt = agent_stmt.where(Agent.agent_name == agent_name)
        if agent_version:
            agent_stmt = agent_stmt.where(Agent.agent_version == agent_version)
        agents = list((await session.scalars(agent_stmt)).all())

        runs_by_agent: dict[int, list[AgentRun]] = defaultdict(list)
        for r in runs:
            runs_by_agent[r.agent_id].append(r)

        entries: list[dict[str, Any]] = []
        for ag in agents:
            ag_runs = runs_by_agent.get(ag.id, [])
            if dataset_id and not ag_runs:
                continue

            total = len(ag_runs)
            completed = sum(1 for r in ag_runs if r.status == "completed")
            completion_rate = round((completed / total) * 100.0, 2) if total else 0.0
            avg_lat = (
                round(sum(float(r.total_latency_ms) for r in ag_runs) / total, 3)
                if total
                else 0.0
            )

            evals = [ev for r in ag_runs for ev in r.evaluations]
            weighted_avg, unweighted_avg = self.compute_weighted_average(evals, weights_map)

            acc_scores = [e.score for e in evals if e.metric_name == "answer_accuracy" and e.score is not None]
            tool_scores = [e.score for e in evals if e.metric_name == "tool_selection" and e.score is not None]
            hall_runs = sum(1 for r in ag_runs if r.hallucination_findings)

            entries.append(
                {
                    "agent_id": ag.agent_id,
                    "agent_name": ag.agent_name,
                    "agent_version": ag.agent_version,
                    "release_date": ag.release_date,
                    "total_runs": total,
                    "completed_runs": completed,
                    "total_evaluations": len(evals),
                    "average_score": weighted_avg if weighted_avg is not None else 0.0,
                    "unweighted_average_score": unweighted_avg if unweighted_avg is not None else 0.0,
                    "answer_accuracy_percent": (
                        round((sum(acc_scores) / len(acc_scores)) * 100.0, 2) if acc_scores else 0.0
                    ),
                    "tool_selection_accuracy_percent": (
                        round((sum(tool_scores) / len(tool_scores)) * 100.0, 2) if tool_scores else 0.0
                    ),
                    "hallucination_rate_percent": (
                        round((hall_runs / total) * 100.0, 2) if total else 0.0
                    ),
                    "completion_rate_percent": completion_rate,
                    "avg_latency_ms": avg_lat,
                }
            )

        entries.sort(
            key=lambda x: (
                x["total_runs"] > 0,
                x["average_score"],
                x["tool_selection_accuracy_percent"],
                -x["hallucination_rate_percent"],
            ),
            reverse=True,
        )
        for idx, item in enumerate(entries, start=1):
            item["rank"] = idx
        return entries

    async def compare_agent_versions(
        self,
        session: AsyncSession,
        *,
        agent_name: str,
        base_version: str,
        target_version: str,
        dataset_id: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> dict[str, Any]:
        """Compare two versions of the same agent across score, accuracy, and hallucination deltas."""
        leaderboard = await self.get_leaderboard(
            session,
            agent_name=agent_name,
            dataset_id=dataset_id,
            start_date=start_date,
            end_date=end_date,
        )
        by_ver = {entry["agent_version"]: entry for entry in leaderboard}
        if base_version not in by_ver:
            raise AnalyticsScopeNotFoundError(
                f"Agent '{agent_name}' version '{base_version}' not found for comparison."
            )
        if target_version not in by_ver:
            raise AnalyticsScopeNotFoundError(
                f"Agent '{agent_name}' version '{target_version}' not found for comparison."
            )

        base = by_ver[base_version]
        target = by_ver[target_version]

        score_delta = round(target["average_score"] - base["average_score"], 4)
        accuracy_delta = round(
            target["answer_accuracy_percent"] - base["answer_accuracy_percent"], 2
        )
        tool_accuracy_delta = round(
            target["tool_selection_accuracy_percent"] - base["tool_selection_accuracy_percent"], 2
        )
        hallucination_delta = round(
            target["hallucination_rate_percent"] - base["hallucination_rate_percent"], 2
        )
        completion_delta = round(
            target["completion_rate_percent"] - base["completion_rate_percent"], 2
        )

        if score_delta > 0 or (score_delta == 0 and hallucination_delta < 0):
            verdict = "improved"
        elif score_delta < 0 or (score_delta == 0 and hallucination_delta > 0):
            verdict = "regressed"
        else:
            verdict = "unchanged"

        return {
            "agent_name": agent_name,
            "base": base,
            "target": target,
            "score_delta": score_delta,
            "accuracy_delta": accuracy_delta,
            "tool_accuracy_delta": tool_accuracy_delta,
            "hallucination_delta": hallucination_delta,
            "completion_rate_delta": completion_delta,
            "verdict": verdict,
        }

    async def create_snapshot(
        self,
        session: AsyncSession,
        *,
        snapshot_type: Literal["leaderboard", "agent", "dataset"],
        scope_key: str = "global",
    ) -> AnalyticsSnapshot:
        """Compute and persist an analytics snapshot for leaderboard, agent, or dataset."""
        payload: dict[str, Any]
        if snapshot_type == "leaderboard":
            entries = await self.get_leaderboard(session)
            payload = {"leaderboard": entries}
        elif snapshot_type == "agent":
            if ":" in scope_key:
                name, ver = scope_key.split(":", 1)
                overview = await self.get_overview_metrics(
                    session, agent_name=name, agent_version=ver
                )
            else:
                overview = await self.get_overview_metrics(session, agent_name=scope_key)
            payload = {"agent_metrics": overview}
        else:
            overview = await self.get_overview_metrics(
                session, dataset_id=None if scope_key == "global" else scope_key
            )
            payload = {"dataset_metrics": overview}

        snap = AnalyticsSnapshot(
            snapshot_id=str(uuid.uuid4()),
            snapshot_type=snapshot_type,
            scope_key=scope_key,
            payload=json.loads(json.dumps(payload, default=str)),
            computed_at=utc_now(),
        )
        session.add(snap)
        await session.commit()
        await session.refresh(snap)
        return snap

    async def list_snapshots(
        self,
        session: AsyncSession,
        *,
        snapshot_type: Optional[str] = None,
        scope_key: Optional[str] = None,
    ) -> list[AnalyticsSnapshot]:
        stmt = select(AnalyticsSnapshot)
        if snapshot_type:
            stmt = stmt.where(AnalyticsSnapshot.snapshot_type == snapshot_type)
        if scope_key:
            stmt = stmt.where(AnalyticsSnapshot.scope_key == scope_key)
        stmt = stmt.order_by(AnalyticsSnapshot.computed_at.desc(), AnalyticsSnapshot.id.desc())
        return list((await session.scalars(stmt)).all())

    async def list_evaluation_configs(self, session: AsyncSession) -> list[EvaluationConfig]:
        stmt = select(EvaluationConfig).order_by(EvaluationConfig.evaluator_type.asc())
        return list((await session.scalars(stmt)).all())

    async def update_evaluation_config(
        self,
        session: AsyncSession,
        *,
        evaluator_type: str,
        is_enabled: Optional[bool] = None,
        pass_threshold: Optional[float] = None,
        partial_threshold: Optional[float] = None,
        timeout_seconds: Optional[float] = None,
        max_retries: Optional[int] = None,
        metric_weights: Optional[dict[str, float]] = None,
        actor: str = "admin",
    ) -> EvaluationConfig:
        cfg = await session.scalar(
            select(EvaluationConfig).where(EvaluationConfig.evaluator_type == evaluator_type)
        )
        if cfg is None:
            raise AnalyticsScopeNotFoundError(
                f"EvaluationConfig '{evaluator_type}' not found."
            )

        prev = {
            "is_enabled": cfg.is_enabled,
            "pass_threshold": cfg.pass_threshold,
            "partial_threshold": cfg.partial_threshold,
            "timeout_seconds": cfg.timeout_seconds,
            "max_retries": cfg.max_retries,
            "metric_weights": cfg.metric_weights,
        }

        if is_enabled is not None:
            cfg.is_enabled = is_enabled
        if pass_threshold is not None:
            cfg.pass_threshold = pass_threshold
        if partial_threshold is not None:
            cfg.partial_threshold = partial_threshold
        if timeout_seconds is not None:
            cfg.timeout_seconds = timeout_seconds
        if max_retries is not None:
            cfg.max_retries = max_retries
        if metric_weights is not None:
            merged = dict(cfg.metric_weights or {})
            merged.update(metric_weights)
            cfg.metric_weights = merged

        new_val = {
            "is_enabled": cfg.is_enabled,
            "pass_threshold": cfg.pass_threshold,
            "partial_threshold": cfg.partial_threshold,
            "timeout_seconds": cfg.timeout_seconds,
            "max_retries": cfg.max_retries,
            "metric_weights": cfg.metric_weights,
        }
        await self._audit.record_change(
            session,
            entity_type="evaluation_config",
            entity_id=evaluator_type,
            change_type="update",
            actor=actor,
            previous_value=prev,
            new_value=new_val,
            commit=False,
        )

        await session.commit()
        await session.refresh(cfg)
        return cfg
