from database import execute, query

_SELECT = """
SELECT se.*, r.skill_label, r.sender_id, r.receiver_id,
       CASE WHEN r.sender_id = %s THEN r.receiver_id ELSE r.sender_id END AS partner_id,
       CASE WHEN r.sender_id = %s THEN v.full_name ELSE s.full_name END AS partner_name,
       CASE WHEN r.sender_id = %s THEN v.profile_image ELSE s.profile_image END AS partner_image,
       CASE WHEN r.sender_id = %s THEN 'learning' ELSE 'teaching' END AS my_role,
       DATE_ADD(se.scheduled_at, INTERVAL se.duration_minutes MINUTE) AS ends_at,
       (SELECT COUNT(*) FROM reviews rv
         WHERE rv.session_id = se.session_id AND rv.reviewer_id = %s) AS my_review
  FROM sessions se
  JOIN requests r ON r.request_id = se.request_id
  JOIN users s ON s.user_id = r.sender_id
  JOIN users v ON v.user_id = r.receiver_id
"""


def _p(user_id):
    return (user_id,) * 5


def for_user(user_id):
    rows = query(
        _SELECT + " WHERE r.sender_id = %s OR r.receiver_id = %s ORDER BY se.scheduled_at",
        _p(user_id) + (user_id, user_id),
    )
    return rows


def get(session_id, user_id):
    return query(_SELECT + " WHERE se.session_id = %s", _p(user_id) + (session_id,), one=True)


def for_request(request_id, user_id):
    return query(_SELECT + " WHERE se.request_id = %s ORDER BY se.scheduled_at",
                 _p(user_id) + (request_id,))


def clash(request_id, scheduled_at, duration):
    """A scheduled session of this exchange overlapping the new time slot."""
    return query(
        """SELECT session_id FROM sessions
            WHERE request_id = %s AND status = 'SCHEDULED'
              AND scheduled_at < DATE_ADD(%s, INTERVAL %s MINUTE)
              AND DATE_ADD(scheduled_at, INTERVAL duration_minutes MINUTE) > %s""",
        (request_id, scheduled_at, duration, scheduled_at),
        one=True,
    )


def create(request_id, created_by, topic, scheduled_at, duration, mode, location):
    session_id, _ = execute(
        """INSERT INTO sessions (request_id, created_by, topic, scheduled_at,
                                 duration_minutes, mode, location)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (request_id, created_by, topic, scheduled_at, duration, mode, location),
    )
    return session_id


def create_in(cur, request_id, created_by, topic, scheduled_at, duration=60, mode="Online", location=None):
    cur.execute(
        """INSERT INTO sessions (request_id, created_by, topic, scheduled_at,
                                 duration_minutes, mode, location)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (request_id, created_by, topic, scheduled_at, duration, mode, location),
    )


def complete(session_id, user_id):
    """SCHEDULED -> COMPLETED, only by a participant, only once it has started."""
    _, n = execute(
        """UPDATE sessions se JOIN requests r ON r.request_id = se.request_id
              SET se.status = 'COMPLETED', se.completed_at = NOW()
            WHERE se.session_id = %s AND se.status = 'SCHEDULED'
              AND se.scheduled_at <= NOW()
              AND (r.sender_id = %s OR r.receiver_id = %s)""",
        (session_id, user_id, user_id),
    )
    return n == 1


def cancel(session_id, user_id):
    """SCHEDULED -> CANCELLED, only by a participant."""
    _, n = execute(
        """UPDATE sessions se JOIN requests r ON r.request_id = se.request_id
              SET se.status = 'CANCELLED'
            WHERE se.session_id = %s AND se.status = 'SCHEDULED'
              AND (r.sender_id = %s OR r.receiver_id = %s)""",
        (session_id, user_id, user_id),
    )
    return n == 1


def stats(user_id):
    row = query(
        """SELECT SUM(se.status = 'SCHEDULED' AND se.scheduled_at >= NOW()) AS upcoming,
                  SUM(se.status = 'SCHEDULED' AND se.scheduled_at < NOW())  AS awaiting,
                  SUM(se.status = 'COMPLETED') AS completed,
                  SUM(se.status = 'COMPLETED' AND r.receiver_id = %s) AS taught,
                  SUM(se.status = 'COMPLETED' AND r.sender_id = %s)   AS learned,
                  COALESCE(SUM(CASE WHEN se.status = 'COMPLETED' THEN se.duration_minutes END), 0) AS minutes
             FROM sessions se JOIN requests r ON r.request_id = se.request_id
            WHERE r.sender_id = %s OR r.receiver_id = %s""",
        (user_id, user_id, user_id, user_id),
        one=True,
    )
    return {k: int(v or 0) for k, v in row.items()}
