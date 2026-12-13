"""Top-level API v1 router."""

from fastapi import APIRouter

from app.api.v1.agents import router as agents_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.audit import router as audit_router
from app.api.v1.benchmarks import router as benchmarks_router
from app.api.v1.datasets import router as datasets_router
from app.api.v1.evaluations import router as evaluations_router
from app.api.v1.reviews import router as reviews_router
from app.api.v1.runs import router as runs_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(agents_router)
api_router.include_router(runs_router)
api_router.include_router(evaluations_router)
api_router.include_router(reviews_router)
api_router.include_router(analytics_router)
api_router.include_router(datasets_router)
api_router.include_router(benchmarks_router)
api_router.include_router(audit_router)
