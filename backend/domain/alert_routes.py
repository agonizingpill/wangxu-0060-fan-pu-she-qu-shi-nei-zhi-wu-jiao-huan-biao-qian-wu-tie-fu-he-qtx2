"""Issue pot alerts and run a traceable shape comparison."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from core.jobs import enqueue
from domain import alerts, assessments, shape_readings

router=APIRouter(tags=["Shape and tag evidence"])


@router.post("/shape-references",status_code=201)
def calibrate(body:shape_readings.Reference,_user=Depends(allow("admin"))):
    with transaction() as conn:
        return shape_readings.add(conn,body)


@router.post("/pots/{pot}/alerts",status_code=201)
def add_alert(pot:str,body:alerts.Alert,_user=Depends(allow("operator","admin"))):
    with transaction() as conn:
        return alerts.add(conn,pot,body)


@router.get("/alerts/{code}")
def alert(code:str,_user=Depends(allow())):
    with transaction() as conn:
        return alerts.get(conn,code)


@router.post("/alerts/{code}/compare",status_code=202)
def compare(code:str,_user=Depends(allow("operator","admin"))):
    with transaction() as conn:
        alerts.get(conn,code)
        return enqueue(conn,"classify_shape",{"alert":code})


@router.get("/shape-assessments/{ident}")
def assessment(ident:int,_user=Depends(allow())):
    with transaction() as conn:
        return assessments.get(conn,ident)
