from uuid import uuid4

from app.db.database import pool


_CASE_FILTERS = """
WHERE (%(owner_id)s::bigint IS NULL OR submitted_by = %(owner_id)s)
  AND (%(owner_id)s IS NOT NULL OR status <> 'draft')
  AND (%(status)s::text = 'all' OR status = %(status)s::text)
  AND (%(search)s::text = '' OR strpos(case_code, %(search)s::text) > 0 OR strpos(patient_code, %(search)s::text) > 0)
"""


def list_cases(owner_id, status, search, limit, offset):
    params = {"owner_id": owner_id, "status": status, "search": search, "limit": limit, "offset": offset}
    with pool.connection() as conn:
        items = conn.execute(
            f"""SELECT id, case_code, patient_code, lesion_location, status, updated_at
            FROM lesion_cases {_CASE_FILTERS}
            ORDER BY updated_at DESC, id DESC LIMIT %(limit)s OFFSET %(offset)s""", params,
        ).fetchall()
        total = conn.execute(f"SELECT count(*) AS total FROM lesion_cases {_CASE_FILTERS}", params).fetchone()["total"]
        return items, total


def _record_event(conn, case_id, event, actor, note=None):
    conn.execute(
        "INSERT INTO lesion_case_events (case_id, event, actor, note) VALUES (%s, %s, %s, %s)",
        (case_id, event, actor, note or None),
    )


def create_case(patient_code, location, reason, user):
    case_id = uuid4()
    with pool.connection() as conn:
        row = conn.execute(
            """INSERT INTO lesion_cases
            (id, case_code, patient_code, lesion_location, referral_reason, submitted_by, submitted_by_name)
            VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING *""",
            (case_id, f"HS-DEMO-{case_id.hex[:12].upper()}", patient_code, location, reason, user["id"], user["username"]),
        ).fetchone()
        _record_event(conn, case_id, "draft", user["username"])
        return row


def get_case(case_id, owner_id):
    with pool.connection() as conn:
        return conn.execute(
            """SELECT * FROM lesion_cases WHERE id = %(case_id)s
            AND (%(owner_id)s::bigint IS NULL OR submitted_by = %(owner_id)s)
            AND (%(owner_id)s IS NOT NULL OR status <> 'draft')""",
            {"case_id": case_id, "owner_id": owner_id},
        ).fetchone()


def case_content(case_id):
    with pool.connection() as conn:
        images = conn.execute(
            """SELECT i.id, i.image_type, i.created_at, p.prediction_id, p.predicted_class, p.confidence
            FROM lesion_case_images i
            LEFT JOIN LATERAL (
                SELECT prediction_id, predicted_class, confidence FROM predictions
                WHERE case_image_id = i.id ORDER BY created_at DESC, id DESC LIMIT 1
            ) p ON true
            WHERE i.case_id = %s ORDER BY i.created_at, i.id""",
            (case_id,),
        ).fetchall()
        events = conn.execute(
            "SELECT event, actor, note, created_at FROM lesion_case_events WHERE case_id = %s ORDER BY id",
            (case_id,),
        ).fetchall()
        return images, events


def add_image(case_id, image_id, key, content_type, image_type, user, expected_updated_at):
    with pool.connection() as conn:
        case = conn.execute("SELECT status, submitted_by, updated_at FROM lesion_cases WHERE id = %s FOR UPDATE", (case_id,)).fetchone()
        if (case is None or case["submitted_by"] != user["id"] or case["updated_at"] != expected_updated_at
                or case["status"] not in ("draft", "needs_info")):
            return None
        count = conn.execute(
            "SELECT count(*) AS total FROM lesion_case_images WHERE case_id = %s", (case_id,),
        ).fetchone()["total"]
        if count >= 12:
            return None
        row = conn.execute(
            """INSERT INTO lesion_case_images (id, case_id, object_key, content_type, image_type, created_at)
            VALUES (%s, %s, %s, %s, %s, clock_timestamp()) RETURNING id, image_type, created_at""",
            (image_id, case_id, key, content_type, image_type),
        ).fetchone()
        _record_event(conn, case_id, "image_added", user["username"])
        return row


def get_image(case_id, image_id):
    with pool.connection() as conn:
        return conn.execute(
            "SELECT id, object_key, content_type, image_type FROM lesion_case_images WHERE case_id = %s AND id = %s",
            (case_id, image_id),
        ).fetchone()


def transition(case_id, current_status, target, user, *, expected_updated_at, note=None, assessment=None,
               label=None, next_action=None):
    params = {"case_id": case_id, "current": current_status, "target": target,
              "actor": user["username"], "note": note, "assessment": assessment, "expected": expected_updated_at,
              "label": label, "next_action": next_action}
    with pool.connection() as conn:
        row = conn.execute(
            """UPDATE lesion_cases
            SET status = %(target)s::text, updated_at = clock_timestamp(),
                supplement_request = CASE
                    WHEN %(target)s::text = 'needs_info' THEN %(note)s::text
                    WHEN %(target)s::text = 'submitted' THEN NULL ELSE supplement_request END,
                clinical_note = CASE WHEN %(target)s::text = 'completed' THEN %(note)s::text ELSE clinical_note END,
                clinical_assessment = CASE WHEN %(target)s::text = 'completed' THEN %(assessment)s ELSE clinical_assessment END,
                clinical_label = CASE WHEN %(target)s::text = 'completed' THEN %(label)s ELSE clinical_label END,
                next_action = CASE WHEN %(target)s::text = 'completed' THEN %(next_action)s ELSE next_action END,
                reviewed_by = CASE WHEN %(target)s::text = 'completed' THEN %(actor)s ELSE reviewed_by END,
                reviewed_at = CASE WHEN %(target)s::text = 'completed' THEN now() ELSE reviewed_at END
            WHERE id = %(case_id)s AND status = %(current)s::text AND updated_at = %(expected)s
              AND (%(target)s::text <> 'submitted' OR EXISTS (
                  SELECT 1 FROM lesion_case_images i WHERE i.case_id = lesion_cases.id
              ))
              AND (%(target)s::text <> 'submitted' OR %(current)s::text <> 'needs_info' OR %(note)s::text IS NOT NULL OR EXISTS (
                  SELECT 1 FROM lesion_case_images i
                  WHERE i.case_id = lesion_cases.id AND i.created_at >= lesion_cases.updated_at
              ))
            RETURNING *""",
            params,
        ).fetchone()
        if row is not None:
            _record_event(conn, case_id, target, user["username"], note)
        return row
