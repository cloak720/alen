from database import execute, query, scalar


def conversations(user_id):
    return query(
        """SELECT r.request_id, r.skill_label, r.sender_id, r.receiver_id,
                  p.user_id AS partner_id, p.full_name AS partner_name,
                  p.profile_image AS partner_image, p.department AS partner_department,
                  CASE WHEN r.sender_id = %s THEN 'learning' ELSE 'teaching' END AS my_role,
                  lm.message_text AS last_text, lm.sent_at AS last_at, lm.sender_id AS last_sender,
                  (SELECT COUNT(*) FROM messages m
                    WHERE m.request_id = r.request_id AND m.sender_id <> %s AND m.is_read = 0) AS unread
             FROM requests r
             JOIN users p ON p.user_id = IF(r.sender_id = %s, r.receiver_id, r.sender_id)
             LEFT JOIN messages lm ON lm.message_id = (
                   SELECT MAX(message_id) FROM messages WHERE request_id = r.request_id)
            WHERE r.status = 'ACCEPTED' AND (r.sender_id = %s OR r.receiver_id = %s)
            ORDER BY COALESCE(lm.sent_at, r.responded_at) DESC""",
        (user_id, user_id, user_id, user_id, user_id),
    )


def messages(request_id, after_id=0, limit=300):
    return query(
        """SELECT m.message_id, m.sender_id, m.message_text, m.sent_at, m.is_read,
                  u.full_name AS sender_name
             FROM messages m JOIN users u ON u.user_id = m.sender_id
            WHERE m.request_id = %s AND m.message_id > %s
            ORDER BY m.message_id
            LIMIT %s""",
        (request_id, after_id, limit),
    )


def send(request_id, sender_id, text):
    message_id, _ = execute(
        "INSERT INTO messages (request_id, sender_id, message_text) VALUES (%s, %s, %s)",
        (request_id, sender_id, text),
    )
    return message_id


def mark_read(request_id, reader_id):
    execute(
        """UPDATE messages SET is_read = 1
            WHERE request_id = %s AND sender_id <> %s AND is_read = 0""",
        (request_id, reader_id),
    )


def unread_total(user_id):
    return int(scalar(
        """SELECT COUNT(*) FROM messages m
             JOIN requests r ON r.request_id = m.request_id
            WHERE r.status = 'ACCEPTED' AND (r.sender_id = %s OR r.receiver_id = %s)
              AND m.sender_id <> %s AND m.is_read = 0""",
        (user_id, user_id, user_id),
    ) or 0)
