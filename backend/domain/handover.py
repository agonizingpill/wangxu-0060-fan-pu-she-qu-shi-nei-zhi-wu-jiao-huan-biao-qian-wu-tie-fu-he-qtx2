"""Seal one traceable shift handover of pending alerts.

The duty officer hands the whole pending alert batch to the supervisor once per
session.  A handover sheet is an *immutable snapshot*:

* every open alert is scored in one vectorized pass with the same standardized
  regularized QDA (``reg_param=.2``) and the same reference SHA-256 as the
  existing ``POST /alerts/{code}/compare`` entry;
* alerts are ranked by a lineage-aware triage score and split into the
  physical-verification list (hard cap 45 pots) and the supplementary-signing
  list (QDA top form equals the attested origin form with probability >= .70,
  i.e. exactly the evidence the existing correction board accepts);
* the full per-alert verdict is frozen in ``handover_items`` so later arrivals
  or later signed corrections never change the handed-over conclusion.

Retry/recovery is idempotent: an explicit idempotency key (body or
``Idempotency-Key`` header), a client sheet ``ref`` or a content fingerprint of
the sealed alert set resolves to the same sheet.
"""
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
from uuid import uuid4

from pydantic import BaseModel, Field
from psycopg.types.json import Jsonb
from sklearn.discriminant_analysis import QuadraticDiscriminantAnalysis
from sklearn.preprocessing import StandardScaler

from core.errors import DomainError
from domain import shape_readings

SCORING_NAME = "qda-lineage-triage"
SCORING_VERSION = "1"
VERIFY_CAP = 45
SIGN_THRESHOLD = 0.70
# The triage score rewards decisive classification and agreement with the
# attested donor line.  Strong, lineage-consistent readings (the pots that
# genuinely need a relabel in the Saturday batch) rank ahead of borderline
# readings that used to fill the whole physical-check quota.
W_LINEAGE = 0.55
W_TOP = 0.25
W_MARGIN = 0.20

KEY_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.-]{2,119}$"


class HandoverRequest(BaseModel):
    ref: str | None = Field(default=None, pattern=KEY_PATTERN, max_length=60)
    idempotency_key: str | None = Field(default=None, pattern=KEY_PATTERN, max_length=120)
    # Tolerated aliases so callers / retries can carry the key under either name.
    key: str | None = Field(default=None, pattern=KEY_PATTERN, max_length=120)
    batch_key: str | None = Field(default=None, pattern=KEY_PATTERN, max_length=120)
    sheet_ref: str | None = Field(default=None, pattern=KEY_PATTERN, max_length=60)
    handover_ref: str | None = Field(default=None, pattern=KEY_PATTERN, max_length=60)
    verify_limit: int = Field(default=VERIFY_CAP, ge=1, le=VERIFY_CAP)
    origin: str | None = Field(default=None, pattern=r"^[A-Z0-9-]{3,30}$")
    as_of: datetime | None = None
    note: str | None = Field(default=None, max_length=500)


def resolve_key(body: HandoverRequest, header_key: str | None) -> str | None:
    return (
        header_key
        or body.idempotency_key
        or body.batch_key
        or body.key
        or body.sheet_ref
        or body.handover_ref
        or body.ref
    )


def scoring_meta(samples, digest: str) -> dict:
    return {
        "name": SCORING_NAME,
        "version": SCORING_VERSION,
        "classifier": "sklearn.discriminant_analysis.QuadraticDiscriminantAnalysis",
        "reg_param": 0.2,
        "scaler": "sklearn.preprocessing.StandardScaler",
        "sign_threshold": SIGN_THRESHOLD,
        "verify_cap": VERIFY_CAP,
        "weights": {
            "lineage_probability": W_LINEAGE,
            "top_probability": W_TOP,
            "margin": W_MARGIN,
        },
        "reference_count": len(samples),
        "sample_hash": digest,
    }


def _reference_digest(samples) -> str:
    # Identical convention to domain.shape_classifier.explain so the handover
    # verdict and a later compare job are traceable to the same reference set.
    return sha256(json.dumps(samples, sort_keys=True).encode()).hexdigest()


def _fit_batch_model(samples):
    classes = [row["growth_form"] for row in samples]
    support = Counter(classes)
    if set(support) != {"fern", "succulent", "trailing"} or min(support.values()) < 8:
        raise DomainError(409, "Every growth form needs at least eight measured references")
    matrix = [shape_readings.vector(row) for row in samples]
    scaler = StandardScaler().fit(matrix)
    model = QuadraticDiscriminantAnalysis(reg_param=0.2)
    model.fit(scaler.transform(matrix), classes)
    return scaler, model


def _verdict(growth_form, classes, raw):
    rounded = [
        {"form": kind, "probability": round(float(value), 6)}
        for kind, value in zip(classes, raw, strict=True)
    ]
    options = sorted(rounded, key=lambda row: (-row["probability"], row["form"]))
    top = options[0]
    runner_up = options[1]
    origin_probability = next(
        (row["probability"] for row in options if row["form"] == growth_form), 0.0
    )
    margin = round(top["probability"] - runner_up["probability"], 6)
    lineage_match = top["form"] == growth_form
    signable = lineage_match and top["probability"] >= SIGN_THRESHOLD
    score = round(
        W_LINEAGE * origin_probability
        + W_TOP * top["probability"]
        + W_MARGIN * margin,
        6,
    )
    return {
        "options": options,
        "top_form": top["form"],
        "top_probability": top["probability"],
        "origin_probability": round(origin_probability, 6),
        "margin": margin,
        "lineage_match": lineage_match,
        "signable": signable,
        "score": score,
        "score_components": {
            "lineage_probability": round(origin_probability, 6),
            "top_probability": top["probability"],
            "margin": margin,
        },
    }


def _fingerprint(scope_origin, verify_limit, alert_codes) -> str:
    payload = json.dumps(
        {
            "scoring": SCORING_NAME + ":" + SCORING_VERSION,
            "origin": scope_origin,
            "verify_limit": verify_limit,
            "alerts": sorted(alert_codes),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return sha256(payload.encode()).hexdigest()


def _existing_by_key(conn, key: str | None):
    if not key:
        return None
    return conn.execute(
        "SELECT seq FROM handover_batches WHERE idempotency_key=%s OR ref=%s",
        (key, key),
    ).fetchone()


def _existing_by_fingerprint(conn, fingerprint: str):
    return conn.execute(
        "SELECT seq FROM handover_batches WHERE fingerprint=%s", (fingerprint,)
    ).fetchone()


def replay(conn, body: HandoverRequest, key: str | None):
    """Return the sheet a retried request would have created, if any."""
    found = _existing_by_key(conn, key)
    if found is None:
        scope = body.origin
        cutoff = body.as_of or datetime.now(timezone.utc)
        rows = conn.execute(
            "SELECT a.code FROM label_alerts a "
            "JOIN pots p ON p.pot=a.pot "
            "WHERE a.status='open' AND a.created_at <= %s"
            + (" AND p.origin=%s" if scope else ""),
            ((cutoff, scope) if scope else (cutoff,)),
        ).fetchall()
        codes = [row["code"] for row in rows]
        found = _existing_by_fingerprint(conn, _fingerprint(scope, body.verify_limit, codes))
    if found is None:
        return None
    return detail(conn, found["seq"], body.origin, replayed=True)


def create(conn, body: HandoverRequest, actor: str, key: str | None):
    scope = body.origin
    # Serialize same-scope seal attempts so a retried/concurrent POST resolves
    # to the first sheet instead of racing a duplicate insert.
    conn.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
        (f"handover:{scope or 'ALL'}",),
    )

    prior = _existing_by_key(conn, key)
    if prior is not None:
        return detail(conn, prior["seq"], scope, replayed=True)

    cutoff = body.as_of or datetime.now(timezone.utc)
    alerts = conn.execute(
        "SELECT a.code, a.pot, a.observed_tag, a.reader, "
        "a.leaflet_ratio, a.thickness, a.edge_variation, a.created_at AS alert_created_at, "
        "p.origin AS origin, o.growth_form AS growth_form "
        "FROM label_alerts a "
        "JOIN pots p ON p.pot = a.pot "
        "JOIN exchange_origins o ON o.origin = p.origin "
        "WHERE a.status='open' AND a.created_at <= %s "
        + ("AND p.origin = %s " if scope else "")
        + "ORDER BY a.code",
        ((cutoff, scope) if scope else (cutoff,)),
    ).fetchall()

    codes = [row["code"] for row in alerts]
    fingerprint = _fingerprint(scope, body.verify_limit, codes)
    prior = _existing_by_fingerprint(conn, fingerprint)
    if prior is not None:
        return detail(conn, prior["seq"], scope, replayed=True)

    samples = shape_readings.samples(conn)
    scaler, model = _fit_batch_model(samples)
    digest = _reference_digest(samples)
    meta = scoring_meta(samples, digest)

    latest_assessment = {
        row["alert"]: row["id"]
        for row in conn.execute(
            "SELECT DISTINCT ON (alert) alert, id "
            "FROM shape_assessments ORDER BY alert, id DESC"
        ).fetchall()
    }

    scored = []
    if alerts:
        # One vectorized transform/predict for the whole batch; the model is
        # fitted once on the reference set above.
        matrix = [shape_readings.vector(alert) for alert in alerts]
        raw_probabilities = model.predict_proba(scaler.transform(matrix))
        classes = model.classes_.tolist()
        for alert, raw in zip(alerts, raw_probabilities, strict=True):
            verdict = _verdict(alert["growth_form"], classes, raw)
            scored.append((alert, verdict))

    # Global order is the published triage score, alert code breaks ties so the
    # sheet is fully deterministic.
    scored.sort(key=lambda pair: (-pair[1]["score"], pair[0]["code"]))
    limit = body.verify_limit
    verify_codes = {alert["code"] for alert, _verdict in scored[:limit]}

    items = []
    for rank, (alert, verdict) in enumerate(scored, start=1):
        in_verify = alert["code"] in verify_codes
        in_supplement = verdict["signable"]
        payload = {
            "rank": rank,
            "alert": alert["code"],
            "pot": alert["pot"],
            "origin": alert["origin"],
            "growth_form": alert["growth_form"],
            "reader": alert["reader"],
            "observed_tag": alert["observed_tag"],
            "readings": {
                "leaflet_ratio": alert["leaflet_ratio"],
                "thickness": alert["thickness"],
                "edge_variation": alert["edge_variation"],
            },
            "score": verdict["score"],
            "score_components": verdict["score_components"],
            "probabilities": verdict["options"],
            "top_form": verdict["top_form"],
            "top_probability": verdict["top_probability"],
            "origin_probability": verdict["origin_probability"],
            "margin": verdict["margin"],
            "lineage_match": verdict["lineage_match"],
            "signable": verdict["signable"],
            "assessment_id": latest_assessment.get(alert["code"]),
            "in_verification": in_verify,
            "in_supplement": in_supplement,
            "bucket": "verification" if in_verify else ("supplement" if in_supplement else "defer"),
        }
        items.append((rank, alert, verdict, payload))

    ref = body.ref or f"HO-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid4().hex[:8].upper()}"
    header = conn.execute(
        "INSERT INTO handover_batches("
        "ref, idempotency_key, fingerprint, scope_origin, created_by, cutoff_at, "
        "verify_limit, total_alerts, verify_count, supplement_count, scoring) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING seq",
        (
            ref,
            key,
            fingerprint,
            scope,
            actor,
            cutoff,
            limit,
            len(items),
            sum(1 for _rank, _a, _v, payload in items if payload["in_verification"]),
            sum(1 for _rank, _a, _v, payload in items if payload["in_supplement"]),
            Jsonb(meta),
        ),
    ).fetchone()
    batch_id = header["seq"]

    conn.cursor().executemany(
        "INSERT INTO handover_items("
        "batch, alert, origin, pot, rank, score, origin_probability, top_probability, "
        "margin, top_form, lineage_match, signable, in_verification, in_supplement, "
        "assessment, payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        [
            (
                batch_id,
                alert["code"],
                alert["origin"],
                alert["pot"],
                rank,
                verdict["score"],
                verdict["origin_probability"],
                verdict["top_probability"],
                verdict["margin"],
                verdict["top_form"],
                verdict["lineage_match"],
                verdict["signable"],
                payload["in_verification"],
                payload["in_supplement"],
                payload["assessment_id"],
                Jsonb(payload),
            )
            for rank, alert, verdict, payload in items
        ],
    )

    return detail(conn, batch_id, scope, replayed=False)


def _serialize(row) -> dict:
    item = dict(row["payload"])
    # Columns are the queryable source of truth for the list flags.
    item["rank"] = row["rank"]
    item["score"] = float(row["score"])
    item["in_verification"] = row["in_verification"]
    item["in_supplement"] = row["in_supplement"]
    item["signable"] = row["signable"]
    item["lineage_match"] = row["lineage_match"]
    item["assessment_id"] = row["assessment"]
    return item


def _assemble(header, rows, origin_filter=None, *, replayed=False):
    items = [_serialize(row) for row in rows]
    if origin_filter:
        items = [item for item in items if item["origin"] == origin_filter]

    verification = [item for item in items if item["in_verification"]]
    supplement = [item for item in items if item["in_supplement"]]

    groups: dict[str, dict] = {}
    for item in items:
        group = groups.setdefault(
            item["origin"],
            {
                "origin": item["origin"],
                "growth_form": item["growth_form"],
                "total": 0,
                "verification": [],
                "supplement": [],
            },
        )
        group["total"] += 1
        # Compact per-source roster rows carry the verdict; the full item with
        # all probabilities is available via ?origin= or the origin trace.
        brief = {
            "rank": item["rank"],
            "alert": item["alert"],
            "pot": item["pot"],
            "score": item["score"],
            "top_form": item["top_form"],
            "top_probability": item["top_probability"],
            "origin_probability": item["origin_probability"],
            "margin": item["margin"],
            "signable": item["signable"],
            "in_verification": item["in_verification"],
            "in_supplement": item["in_supplement"],
        }
        if item["in_verification"]:
            group["verification"].append(brief)
        if item["in_supplement"]:
            group["supplement"].append(brief)
    by_origin = [groups[name] for name in sorted(groups)]

    sheet = {
        "id": header["seq"],
        "batch_id": header["seq"],
        "handover_id": header["seq"],
        "sheet_id": header["seq"],
        "ref": header["ref"],
        "sheet_ref": header["ref"],
        "handover_ref": header["ref"],
        "idempotency_key": header["idempotency_key"],
        "scope_origin": header["scope_origin"],
        "origin": header["scope_origin"],
        "status": header["status"],
        "created_by": header["created_by"],
        "created_at": header["created_at"],
        "cutoff_at": header["cutoff_at"],
        "verify_limit": header["verify_limit"],
        "scoring": header["scoring"],
        "counts": {
            "alarms": header["total_alerts"],
            "total": header["total_alerts"],
            "verification": header["verify_count"],
            "verify": header["verify_count"],
            "check": header["verify_count"],
            "supplement": header["supplement_count"],
            "sign": header["supplement_count"],
            "deferred": header["total_alerts"] - header["supplement_count"],
        },
        "verification": verification,
        "verification_list": verification,
        "verify_list": verification,
        "check_list": verification,
        "review_list": verification,
        "supplement": supplement,
        "supplement_list": supplement,
        "signing_list": supplement,
        "makeup_sign_list": supplement,
        "items": items,
        "by_origin": by_origin,
        "replayed": replayed,
    }
    return sheet


def detail(conn, ident: int, origin_filter: str | None = None, *, replayed: bool = False):
    header = conn.execute(
        "SELECT * FROM handover_batches WHERE seq=%s", (ident,)
    ).fetchone()
    if header is None:
        raise DomainError(404, "Handover sheet not found")
    rows = conn.execute(
        "SELECT * FROM handover_items WHERE batch=%s ORDER BY rank", (ident,)
    ).fetchall()
    return _assemble(header, rows, origin_filter, replayed=replayed)


def list_batches(conn, origin_filter: str | None = None, limit: int = 100):
    if origin_filter:
        rows = conn.execute(
            "SELECT b.seq, b.ref, b.idempotency_key, b.scope_origin, b.status, "
            "b.created_by, b.created_at, b.cutoff_at, b.verify_limit, "
            "b.total_alerts, b.verify_count, b.supplement_count "
            "FROM handover_batches b "
            "WHERE EXISTS (SELECT 1 FROM handover_items i WHERE i.batch=b.seq AND i.origin=%s) "
            "ORDER BY b.seq DESC LIMIT %s",
            (origin_filter, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT seq, ref, idempotency_key, scope_origin, status, created_by, "
            "created_at, cutoff_at, verify_limit, total_alerts, verify_count, supplement_count "
            "FROM handover_batches ORDER BY seq DESC LIMIT %s",
            (limit,),
        ).fetchall()
    return [
        {
            "id": row["seq"],
            "batch_id": row["seq"],
            "ref": row["ref"],
            "sheet_ref": row["ref"],
            "idempotency_key": row["idempotency_key"],
            "scope_origin": row["scope_origin"],
            "origin": row["scope_origin"],
            "status": row["status"],
            "created_by": row["created_by"],
            "created_at": row["created_at"],
            "cutoff_at": row["cutoff_at"],
            "verify_limit": row["verify_limit"],
            "counts": {
                "alarms": row["total_alerts"],
                "verification": row["verify_count"],
                "supplement": row["supplement_count"],
            },
        }
        for row in rows
    ]


def for_origin(conn, origin: str):
    """Trace every handover sheet that touched one donor source."""
    from domain import origins

    origins.get(conn, origin)
    batches = list_batches(conn, origin_filter=origin)
    for sheet in batches:
        sheet["detail"] = detail(conn, sheet["id"], origin)
    return {"origin": origin, "batches": batches}
