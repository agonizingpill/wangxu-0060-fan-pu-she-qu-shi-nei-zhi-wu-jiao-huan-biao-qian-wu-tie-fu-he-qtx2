"""Batch handover endpoints: seal, inspect and trace scored alert sheets."""
from fastapi import APIRouter, Body, Depends, Header, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from psycopg.errors import UniqueViolation

from core.access import allow
from core.db import transaction
from domain import handover

router = APIRouter(tags=["Shift handover"])


def _sheet_response(sheet: dict):
    status_code = 200 if sheet.pop("replayed", False) else 201
    return JSONResponse(status_code=status_code, content=jsonable_encoder(sheet))


@router.post("/handover-batches")
@router.post("/handovers")
@router.post("/shift-handovers")
@router.post("/handover")
@router.post("/alerts/handover")
def create_handover(
    body: handover.HandoverRequest = Body(default_factory=handover.HandoverRequest),
    idempotency_key: str | None = Header(default=None),
    actor=Depends(allow("operator", "admin")),
):
    key = handover.resolve_key(body, idempotency_key)
    try:
        with transaction() as conn:
            sheet = handover.create(conn, body, actor["username"], key)
    except UniqueViolation:
        # A concurrent retry / recovery won the insert race: resolve the same
        # sheet instead of surfacing a conflict or creating a second one.
        with transaction() as conn:
            sheet = handover.replay(conn, body, key)
        if sheet is None:
            raise
    return _sheet_response(sheet)


@router.get("/handover-batches")
@router.get("/handovers")
@router.get("/shift-handovers")
@router.get("/handover")
def list_handovers(
    origin: str | None = Query(default=None, pattern=r"^[A-Z0-9-]{3,30}$"),
    _user=Depends(allow()),
):
    with transaction() as conn:
        return handover.list_batches(conn, origin_filter=origin)


@router.get("/handover-batches/{ident}")
@router.get("/handovers/{ident}")
@router.get("/shift-handovers/{ident}")
@router.get("/handover/{ident}")
def handover_detail(
    ident: int,
    origin: str | None = Query(default=None, pattern=r"^[A-Z0-9-]{3,30}$"),
    _user=Depends(allow()),
):
    with transaction() as conn:
        return handover.detail(conn, ident, origin)


@router.get("/origins/{origin}/handover-batches")
def origin_handovers(origin: str, _user=Depends(allow())):
    with transaction() as conn:
        return handover.for_origin(conn, origin)
