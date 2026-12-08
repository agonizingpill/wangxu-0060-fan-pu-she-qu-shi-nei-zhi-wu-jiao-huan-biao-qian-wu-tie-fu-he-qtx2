"""Bind the original exchange stub and consignor sign to one propagation line."""
from pydantic import BaseModel, Field

from core.errors import DomainError
from domain import origins


class Proof(BaseModel):
    donor_badge: str = Field(pattern=origins.CODE)
    source_stub: str = Field(pattern=origins.CODE)


def attest(conn, origin, body, witness):
    family=origins.get(conn,origin,lock=True)
    if (family["donor_badge"],family["source_stub"])!=(body.donor_badge,body.source_stub):
        raise DomainError(409,"Consignor badge and original exchange stub must match this origin")
    return conn.execute(
        "INSERT INTO donor_attestations(origin,donor_badge,source_stub,witness) VALUES(%s,%s,%s,%s) "
        "RETURNING origin,witness,attested_at",(origin,body.donor_badge,body.source_stub,witness),
    ).fetchone()


def require(conn,origin,reviewer):
    row=conn.execute("SELECT witness FROM donor_attestations WHERE origin=%s",(origin,)).fetchone()
    if row is None or row["witness"]==reviewer:
        raise DomainError(409,"An independent donor provenance witness is required")
