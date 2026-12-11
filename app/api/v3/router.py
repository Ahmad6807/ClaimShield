"""Version 3 API router: live payments, storage, court-form ops, analytics."""

from fastapi import APIRouter

from app.api.v3 import analytics, billing, court_forms, storage, tasks

api_router = APIRouter()
api_router.include_router(billing.router)
api_router.include_router(storage.router)
api_router.include_router(court_forms.router)
api_router.include_router(analytics.router)
api_router.include_router(tasks.router)
