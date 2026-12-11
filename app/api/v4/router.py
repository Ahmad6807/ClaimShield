from fastapi import APIRouter

from app.api.v4 import b2b, class_action, efiling, negotiation, webhooks

api_router = APIRouter()
api_router.include_router(negotiation.router)
api_router.include_router(efiling.router)
api_router.include_router(b2b.router)
api_router.include_router(class_action.router)
api_router.include_router(webhooks.router)
