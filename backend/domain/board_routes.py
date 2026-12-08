"""Record donor proof and approve whole-lineage corrections."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import board, provenance

router=APIRouter(tags=["Exchange label correction"])


@router.post("/origins/{origin}/attestation",status_code=201)
def attest(origin:str,body:provenance.Proof,actor=Depends(allow("operator","admin"))):
    with transaction() as conn:
        return provenance.attest(conn,origin,body,actor["username"])


@router.post("/origins/{origin}/board-updates",status_code=201)
def publish(origin:str,body:board.Correction,actor=Depends(allow("admin"))):
    with transaction() as conn:
        return board.sign(conn,origin,body,actor["username"])


@router.get("/board-updates/{ident}")
def detail(ident:int,_user=Depends(allow())):
    with transaction() as conn:
        return board.detail(conn,ident)
