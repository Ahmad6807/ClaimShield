"""Version 1 API router."""

from fastapi import APIRouter

from app.api.v1 import ai_generation, auth, cases, documents, tasks, webhooks

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(cases.router)
api_router.include_router(documents.router)
api_router.include_router(ai_generation.router)
api_router.include_router(tasks.router)
api_router.include_router(webhooks.router)
