"""Persist QDA probabilities against the immutable pot evidence."""
from psycopg.types.json import Jsonb

from core.errors import DomainError
from domain import alerts, origins, shape_classifier, shape_readings


def run(conn, code):
    alert=alerts.get(conn,code)
    origins.pot(conn, alert["pot"], lock=True)
    alert=alerts.get(conn,code)
    if alert["status"]!="open":
        raise DomainError(409,"Pot correction is no longer open")
    samples=shape_readings.samples(conn)
    ranked,digest=shape_classifier.explain(alert,samples)
    return conn.execute(
        "INSERT INTO shape_assessments(alert,options,captures,sample_hash) VALUES(%s,%s,%s,%s) RETURNING *",
        (code,Jsonb(ranked),len(samples),digest),
    ).fetchone()


def get(conn,ident):
    row=conn.execute("SELECT * FROM shape_assessments WHERE id=%s",(ident,)).fetchone()
    if row is None:
        raise DomainError(404,"Shape comparison not found")
    return row
