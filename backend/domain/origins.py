"""Donor-defined exchange lines and physical pot inventory."""
from typing import Literal

from pydantic import BaseModel, Field

from core.errors import DomainError

GrowthForm = Literal["fern","succulent","trailing"]
CODE = r"^[A-Z0-9-]{3,30}$"


class Origin(BaseModel):
    origin: str = Field(pattern=CODE)
    donor_badge: str = Field(pattern=CODE)
    source_stub: str = Field(pattern=CODE)
    growth_form: GrowthForm


class Pot(BaseModel):
    pot: str = Field(pattern=CODE)
    location: str = Field(min_length=3,max_length=50)
    tag: str = Field(pattern=CODE)


def get(conn, origin, *, lock=False):
    sql = "SELECT * FROM exchange_origins WHERE origin=%s"
    row = conn.execute(sql+(" FOR UPDATE" if lock else ""), (origin,)).fetchone()
    if row is None:
        raise DomainError(404,"Donor line not registered")
    return row


def add(conn, body):
    return conn.execute(
        "INSERT INTO exchange_origins VALUES (%s,%s,%s,%s) RETURNING *",
        (body.origin,body.donor_badge,body.source_stub,body.growth_form),
    ).fetchone()


def register_pot(conn, origin, body):
    get(conn,origin,lock=True)
    return conn.execute("INSERT INTO pots VALUES(%s,%s,%s,%s) RETURNING *",
                        (body.pot,origin,body.location,body.tag)).fetchone()


def pot(conn, code, *, lock=False):
    sql = "SELECT * FROM pots WHERE pot=%s"
    row = conn.execute(sql+(" FOR UPDATE" if lock else ""), (code,)).fetchone()
    if row is None:
        raise DomainError(404,"Potted item not found")
    return row
