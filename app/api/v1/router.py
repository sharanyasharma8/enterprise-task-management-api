"""Aggregates all /api/v1 feature routers."""
from fastapi import APIRouter

from app.api.v1 import auth, comments, health, projects, tasks, users

api_router = APIRouter()

api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(projects.router)
api_router.include_router(tasks.router)
api_router.include_router(comments.router)
