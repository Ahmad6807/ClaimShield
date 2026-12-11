"""Version 2 API router."""

from fastapi import APIRouter

from app.api.v2 import analytics, court_forms, mail, responses, tasks

api_router = APIRouter()
api_router.include_router(court_forms.router)
api_router.include_router(mail.router)
api_router.include_router(responses.router)
api_router.include_router(analytics.router)
api_router.include_router(tasks.router)
