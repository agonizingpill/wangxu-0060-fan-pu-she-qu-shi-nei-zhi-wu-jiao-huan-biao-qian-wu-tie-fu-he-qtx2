"""Lock one observed label mismatch per actual pot."""
from pydantic import Field

from core.errors import DomainError
from domain import origins, shape_readings


class Alert(shape_readings.Descriptor):
    code: str = Field(pattern=origins.CODE)
    observed_tag: str = Field(pattern=origins.CODE)
    reader: str = Field(pattern=origins.CODE)


def add(conn, pot, body):
    planted = origins.pot(conn,pot,lock=True)
    if planted["tag"] != body.observed_tag:
        raise DomainError(409,"Observed tag does not match the current physical pot record")
    return conn.execute(
        "INSERT INTO label_alerts(code,pot,observed_tag,reader,leaflet_ratio,thickness,edge_variation) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (body.code,pot,body.observed_tag,body.reader,body.leaflet_ratio,body.thickness,body.edge_variation),
    ).fetchone()


def get(conn,code):
    row=conn.execute("SELECT * FROM label_alerts WHERE code=%s",(code,)).fetchone()
    if row is None:
        raise DomainError(404,"Mislabel alert not found")
    return row
