"""Check complete sibling-pots and protect scope during relabel."""
from core.errors import DomainError
from domain import alerts, assessments


def outgoing(conn,origin):
    return {row["pot"]:row for row in conn.execute(
        "SELECT * FROM pots WHERE origin=%s ORDER BY pot FOR UPDATE",(origin,),
    ).fetchall()}


def validate(conn,bodies,plants,form):
    submitted={row.pot:row for row in bodies}
    if len(submitted)!=len(bodies) or set(submitted)!=set(plants):
        raise DomainError(409,"Relabel must cover every active pot in exactly one donor line")
    new_tags={row.new_tag for row in bodies}
    if len(new_tags)!=len(bodies) or any(row.new_tag==plants[row.pot]["tag"] for row in bodies):
        raise DomainError(409,"Replacement tags must be distinct, each different from its current physical tag")
    for line in bodies:
        alert=alerts.get(conn,line.alert)
        measured=assessments.get(conn,line.assessment)
        if alert["pot"]!=line.pot or alert["observed_tag"]!=plants[line.pot]["tag"] or alert["status"]!="open":
            raise DomainError(409,"Alert does not describe the current label on this pot")
        predicted=measured["options"][0]
        if measured["alert"]!=line.alert or predicted["form"]!=form or predicted["probability"]<.70:
            raise DomainError(409,"Classification evidence conflicts with attested lineage")
