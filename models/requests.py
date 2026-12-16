from database import execute, query, scalar

_SELECT = """
SELECT r.*,
       s.user_id  AS sender_user_id, s.full_name AS sender_name,
       s.department AS sender_department, s.profile_image AS sender_image,
       v.full_name AS receiver_name, v.department AS receiver_department,
       v.profile_image AS receiver_image,
       sk.proficiency_level AS skill_level
  FROM requests r
  JOIN users s  ON s.user_id = r.sender_id
  JOIN users v  ON v.user_id = r.receiver_id
  LEFT JOIN skills sk ON sk.skill_id = r.skill_id
"""


def get(request_id):
    return query(_SELECT + " WHERE r.request_id = %s", (request_id,), one=True)


def incoming(user_id, status=None):
    sql, params = _SELECT + " WHERE r.receiver_id = %s", [user_id]
    if status:
        sql += " AND r.status = %s"
        params.append(status)
    return query(sql + " ORDER BY FIELD(r.status,'PENDING','ACCEPTED','REJECTED','CANCELLED'), r.created_at DESC",
                 tuple(params))


def outgoing(user_id, status=None):
    sql, params = _SELECT + " WHERE r.sender_id = %s", [user_id]
    if status:
        sql += " AND r.status = %s"
        params.append(status)
    return query(sql + " ORDER BY FIELD(r.status,'PENDING','ACCEPTED','REJECTED','CANCELLED'), r.created_at DESC",
                 tuple(params))


def counts(user_id):
    row = query(
        """SELECT SUM(receiver_id = %s AND status = 'PENDING') AS incoming_pending,
                  SUM(sender_id = %s AND status = 'PENDING')   AS outgoing_pending,
                  SUM(status = 'ACCEPTED')                     AS active
             FROM requests WHERE sender_id = %s OR receiver_id = %s""",
        (user_id, user_id, user_id, user_id),
        one=True,
    )
    return {k: int(v or 0) for k, v in row.items()}


def active_between(sender_id, receiver_id, skill_label):
    return scalar(
        """SELECT request_id FROM requests
            WHERE sender_id = %s AND receiver_id = %s AND skill_label = %s
              AND status IN ('PENDING','ACCEPTED')""",
        (sender_id, receiver_id, skill_label),
    )


def active_with(viewer_id, other_id):
    """Pending/accepted requests the viewer has with another student."""
    return query(
        """SELECT request_id, sender_id, receiver_id, skill_label, status
             FROM requests
            WHERE status IN ('PENDING','ACCEPTED')
              AND ((sender_id = %s AND receiver_id = %s)
                OR (sender_id = %s AND receiver_id = %s))""",
        (viewer_id, other_id, other_id, viewer_id),
    )


def create(sender_id, receiver_id, skill, message, proposed_at):
    request_id, _ = execute(
        """INSERT INTO requests (sender_id, receiver_id, skill_id, skill_label, message, proposed_at)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (sender_id, receiver_id, skill["skill_id"], skill["skill_name"], message, proposed_at),
    )
    return request_id


def transition(cur, request_id, actor_id, new_status):
    """Apply one allowed status change. The WHERE clause encodes the rules:

        PENDING -> ACCEPTED   receiver only
        PENDING -> REJECTED   receiver only
        PENDING -> CANCELLED  sender only

    Returns True when exactly one row changed.
    """
    rules = {
        "ACCEPTED": "receiver_id",
        "REJECTED": "receiver_id",
        "CANCELLED": "sender_id",
    }
    column = rules[new_status]
    cur.execute(
        f"""UPDATE requests SET status = %s, responded_at = NOW()
             WHERE request_id = %s AND {column} = %s AND status = 'PENDING'""",
        (new_status, request_id, actor_id),
    )
    return cur.rowcount == 1


def accepted_for(user_id):
    """Accepted exchanges the user is part of (used for scheduling)."""
    return query(
        """SELECT r.request_id, r.skill_label, r.sender_id, r.receiver_id,
                  CASE WHEN r.sender_id = %s THEN v.full_name ELSE s.full_name END AS partner_name,
                  CASE WHEN r.sender_id = %s THEN 'learning' ELSE 'teaching' END AS my_role
             FROM requests r
             JOIN users s ON s.user_id = r.sender_id
             JOIN users v ON v.user_id = r.receiver_id
            WHERE r.status = 'ACCEPTED' AND (r.sender_id = %s OR r.receiver_id = %s)
            ORDER BY partner_name, r.skill_label""",
        (user_id, user_id, user_id, user_id),
    )


def is_participant(req, user_id):
    return req is not None and user_id in (req["sender_id"], req["receiver_id"])
