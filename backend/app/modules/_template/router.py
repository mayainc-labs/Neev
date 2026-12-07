"""FastAPI endpoints. Keep them thin: check permission, call the service, return a schema."""

from fastapi import APIRouter

router = APIRouter(prefix="/template", tags=["template"])
