"""Asynchronous growth-form discrimination."""
from core.errors import DomainError
from domain.assessments import run as assess


def run(conn,kind,payload):
    if kind=="classify_shape":
        return assess(conn,payload["alert"])
    raise DomainError(422,"Unknown growth form job")
