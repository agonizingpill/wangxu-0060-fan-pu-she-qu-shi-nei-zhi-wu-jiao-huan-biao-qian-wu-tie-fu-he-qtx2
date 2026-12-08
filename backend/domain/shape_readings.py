"""Non-destructive observable plant shape measurements and reference labels."""
from typing import Annotated

from pydantic import BaseModel, Field

from domain.origins import CODE, GrowthForm

Fraction = Annotated[float, Field(ge=0,le=1,allow_inf_nan=False)]
METRICS = ("leaflet_ratio","thickness","edge_variation")


class Descriptor(BaseModel):
    leaflet_ratio: Fraction
    thickness: Fraction
    edge_variation: Fraction


class Reference(Descriptor):
    ref: str = Field(pattern=CODE)
    growth_form: GrowthForm


def vector(row):
    return [row[name] for name in METRICS]


def add(conn,row):
    return conn.execute("INSERT INTO reference_shapes VALUES(%s,%s,%s,%s,%s) RETURNING *",
                        (row.ref,row.growth_form,row.leaflet_ratio,row.thickness,row.edge_variation)).fetchone()


def samples(conn):
    return conn.execute("SELECT * FROM reference_shapes ORDER BY ref").fetchall()
