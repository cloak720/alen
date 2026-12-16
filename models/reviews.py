from database import execute, query


def create(session_id, reviewer_id, reviewed_id, rating, feedback):
    review_id, _ = execute(
        """INSERT INTO reviews (session_id, reviewer_id, reviewed_user_id, rating, feedback)
           VALUES (%s, %s, %s, %s, %s)""",
        (session_id, reviewer_id, reviewed_id, rating, feedback),
    )
    return review_id


def received(user_id, limit=None):
    sql = """SELECT rv.*, u.full_name AS reviewer_name, u.profile_image AS reviewer_image,
                    se.topic, r.skill_label,
                    CASE WHEN r.receiver_id = %s THEN 'teaching' ELSE 'learning' END AS context
               FROM reviews rv
               JOIN users u ON u.user_id = rv.reviewer_id
               JOIN sessions se ON se.session_id = rv.session_id
               JOIN requests r ON r.request_id = se.request_id
              WHERE rv.reviewed_user_id = %s
              ORDER BY rv.created_at DESC"""
    params = [user_id, user_id]
    if limit:
        sql += " LIMIT %s"
        params.append(limit)
    return query(sql, tuple(params))


def given(user_id):
    return query(
        """SELECT rv.*, u.full_name AS reviewed_name, u.profile_image AS reviewed_image,
                  se.topic, r.skill_label
             FROM reviews rv
             JOIN users u ON u.user_id = rv.reviewed_user_id
             JOIN sessions se ON se.session_id = rv.session_id
             JOIN requests r ON r.request_id = se.request_id
            WHERE rv.reviewer_id = %s
            ORDER BY rv.created_at DESC""",
        (user_id,),
    )


def pending(user_id):
    """Completed sessions the user took part in but has not reviewed yet."""
    return query(
        """SELECT se.session_id, se.topic, se.scheduled_at, se.completed_at, r.skill_label,
                  CASE WHEN r.sender_id = %s THEN r.receiver_id ELSE r.sender_id END AS partner_id,
                  CASE WHEN r.sender_id = %s THEN v.full_name ELSE s.full_name END AS partner_name,
                  CASE WHEN r.sender_id = %s THEN v.profile_image ELSE s.profile_image END AS partner_image,
                  CASE WHEN r.sender_id = %s THEN 'learning' ELSE 'teaching' END AS my_role
             FROM sessions se
             JOIN requests r ON r.request_id = se.request_id
             JOIN users s ON s.user_id = r.sender_id
             JOIN users v ON v.user_id = r.receiver_id
            WHERE se.status = 'COMPLETED' AND (r.sender_id = %s OR r.receiver_id = %s)
              AND NOT EXISTS (SELECT 1 FROM reviews rv
                               WHERE rv.session_id = se.session_id AND rv.reviewer_id = %s)
            ORDER BY se.completed_at DESC""",
        (user_id,) * 7,
    )


def distribution(user_id):
    rows = query(
        """SELECT rating, COUNT(*) AS n FROM reviews
            WHERE reviewed_user_id = %s GROUP BY rating""",
        (user_id,),
    )
    counts = {i: 0 for i in range(5, 0, -1)}
    for r in rows:
        counts[int(r["rating"])] = int(r["n"])
    total = sum(counts.values())
    return [
        {"stars": k, "count": v, "pct": round(100 * v / total) if total else 0}
        for k, v in counts.items()
    ]
