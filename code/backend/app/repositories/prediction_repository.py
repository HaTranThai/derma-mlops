from psycopg.types.json import Jsonb

from app.db.database import pool

INSERT_SQL = """
INSERT INTO predictions
    (prediction_id, image_key, image_width, image_height, predicted_class, confidence,
     prediction_entropy, confidence_margin, temperature, top_k, latency_ms,
     model_version, data_version, is_low_confidence, is_drift_suspected,
     brightness_score, blur_score, source, submitted_by, case_image_id)
VALUES
    (%(prediction_id)s, %(image_key)s, %(image_width)s, %(image_height)s, %(predicted_class)s,
     %(confidence)s, %(prediction_entropy)s, %(confidence_margin)s, %(temperature)s,
     %(top_k)s, %(latency_ms)s, %(model_version)s, %(data_version)s,
     %(is_low_confidence)s, %(is_drift_suspected)s, %(brightness_score)s, %(blur_score)s,
     %(source)s, %(submitted_by)s, %(case_image_id)s)
ON CONFLICT (prediction_id) DO NOTHING
"""

REVIEW_FIELDS = """
p.prediction_id, p.created_at, p.image_key, p.predicted_class, p.confidence,
p.prediction_entropy, p.confidence_margin, p.temperature, p.top_k,
p.latency_ms, p.model_version, p.data_version, p.is_low_confidence,
CASE WHEN r.review_status = 'reviewed' THEN 'reviewed' ELSE 'pending' END AS review_status,
r.review_label, r.reviewer, r.reviewed_at
"""
PREDICTION_ROWS = """
FROM predictions p
LEFT JOIN reviews r ON r.prediction_id = p.prediction_id
WHERE p.case_image_id IS NULL
  AND (%(owner_id)s::bigint IS NULL OR p.submitted_by = %(owner_id)s)
"""
FILTERS = """
AND (%(status)s = 'all' OR
     (%(status)s = 'pending' AND r.review_status IS DISTINCT FROM 'reviewed') OR
     (%(status)s = 'reviewed' AND r.review_status = 'reviewed'))
AND (%(search)s = '' OR strpos(p.prediction_id, lower(%(search)s)) > 0)
"""

LIST_SQL = f"""
SELECT {REVIEW_FIELDS}
{PREDICTION_ROWS}
{FILTERS}
ORDER BY p.created_at DESC, p.id DESC
LIMIT %(limit)s OFFSET %(offset)s
"""

COUNT_SQL = f"SELECT count(*) AS total {PREDICTION_ROWS} {FILTERS}"
GET_SQL = f"""
SELECT {REVIEW_FIELDS}
{PREDICTION_ROWS}
AND p.prediction_id = %(prediction_id)s
"""


def insert_prediction(record):
    params = dict(record)
    params.setdefault("prediction_entropy", None)
    params.setdefault("confidence_margin", None)
    params.setdefault("temperature", 1.0)
    params.setdefault("submitted_by", None)
    params.setdefault("case_image_id", None)
    params["top_k"] = Jsonb(record["top_k"])
    with pool.connection() as conn:
        conn.execute(INSERT_SQL, params)


def list_predictions(limit, offset, *, owner_id=None, status="all", search=""):
    with pool.connection() as conn:
        params = {"owner_id": owner_id, "status": status, "search": search}
        items = conn.execute(LIST_SQL, {**params, "limit": limit, "offset": offset}).fetchall()
        total = conn.execute(COUNT_SQL, params).fetchone()["total"]
        return items, total


def get_prediction(prediction_id, *, owner_id=None):
    with pool.connection() as conn:
        return conn.execute(GET_SQL, {"prediction_id": prediction_id, "owner_id": owner_id}).fetchone()
