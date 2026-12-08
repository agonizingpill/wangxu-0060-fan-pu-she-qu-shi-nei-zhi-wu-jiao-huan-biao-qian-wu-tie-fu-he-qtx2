"""Control creation and listing of provenance lines and distributed pots."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import origins

router=APIRouter(prefix="/origins",tags=["Exchange origins"])


@router.get("")
def listing(_user=Depends(allow())):
    with transaction() as conn:
        return conn.execute("SELECT origin,growth_form FROM exchange_origins ORDER BY origin").fetchall()


@router.post("",status_code=201)
def register(body:origins.Origin,_user=Depends(allow("admin"))):
    with transaction() as conn:
        return origins.add(conn,body)


@router.get("/{origin}/pots")
def pots(origin:str,_user=Depends(allow())):
    with transaction() as conn:
        origins.get(conn,origin)
        return conn.execute("SELECT * FROM pots WHERE origin=%s ORDER BY pot",(origin,)).fetchall()


@router.post("/{origin}/pots",status_code=201)
def register_pot(origin:str,body:origins.Pot,_user=Depends(allow("operator","admin"))):
    with transaction() as conn:
        return origins.register_pot(conn,origin,body)
