"""Create the immutable correction board and update all tags in one transaction."""
from pydantic import BaseModel, Field

from core.errors import DomainError
from domain import coverage, origins, provenance


class TagChange(BaseModel):
    pot: str = Field(pattern=origins.CODE)
    alert: str = Field(pattern=origins.CODE)
    assessment: int = Field(gt=0)
    new_tag: str = Field(pattern=origins.CODE)


class Correction(BaseModel):
    act_ref: str = Field(pattern=origins.CODE)
    lines: list[TagChange] = Field(min_length=1,max_length=80)


def sign(conn,origin,body,reviewer):
    family=origins.get(conn,origin,lock=True)
    provenance.require(conn,origin,reviewer)
    plants=coverage.outgoing(conn,origin)
    coverage.validate(conn,body.lines,plants,family["growth_form"])
    statement=conn.execute(
        "INSERT INTO board_updates(origin,act_ref,reviewed_by) VALUES(%s,%s,%s) RETURNING seq",
        (origin,body.act_ref,reviewer),
    ).fetchone()
    ident=statement["seq"]
    for row in sorted(body.lines,key=lambda item:item.pot):
        conn.execute("UPDATE pots SET tag=%s WHERE pot=%s",(row.new_tag,row.pot))
        conn.execute("UPDATE label_alerts SET status='replaced' WHERE code=%s",(row.alert,))
        conn.execute(
            "INSERT INTO board_update_lines VALUES (%s,%s,%s,%s,%s,%s)",
            (ident,row.pot,row.alert,row.assessment,plants[row.pot]["tag"],row.new_tag),
        )
    return detail(conn,ident)


def detail(conn,ident):
    header=conn.execute("SELECT * FROM board_updates WHERE seq=%s",(ident,)).fetchone()
    if header is None:
        raise DomainError(404,"Signed correction board not found")
    lines=conn.execute("SELECT * FROM board_update_lines WHERE board=%s ORDER BY pot",(ident,)).fetchall()
    return dict(header,lines=lines)
