"""Compose plant exchange provenance, alerts, and authenticated correction boards."""
from fastapi import APIRouter

from domain import alert_routes, board_routes, handover_routes, origin_routes

router=APIRouter()
for module in (origin_routes,alert_routes,board_routes,handover_routes):
    router.include_router(module.router)
