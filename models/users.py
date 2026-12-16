from database import execute, query, scalar

PUBLIC_FIELDS = """u.user_id, u.full_name, u.email, u.college, u.department,
                   u.bio, u.profile_image, u.created_at"""


def get_by_email(email):
    return query("SELECT * FROM users WHERE email = %s", (email,), one=True)


def get_by_id(user_id):
    return query(
        f"""SELECT {PUBLIC_FIELDS},
                   COALESCE(r.avg_rating, 0) AS avg_rating,
                   COALESCE(r.review_count, 0) AS review_count
              FROM users u
              LEFT JOIN (SELECT reviewed_user_id, AVG(rating) AS avg_rating,
                                COUNT(*) AS review_count
                           FROM reviews GROUP BY reviewed_user_id) r
                     ON r.reviewed_user_id = u.user_id
             WHERE u.user_id = %s""",
        (user_id,),
        one=True,
    )


def get_password_hash(user_id):
    return scalar("SELECT password FROM users WHERE user_id = %s", (user_id,))


def email_exists(email, exclude_id=None):
    if exclude_id:
        return bool(scalar("SELECT 1 FROM users WHERE email = %s AND user_id <> %s",
                           (email, exclude_id)))
    return bool(scalar("SELECT 1 FROM users WHERE email = %s", (email,)))


def create(full_name, email, password_hash, college, department, bio=None):
    user_id, _ = execute(
        """INSERT INTO users (full_name, email, password, college, department, bio)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (full_name, email, password_hash, college, department, bio),
    )
    return user_id


def update_profile(user_id, full_name, email, college, department, bio):
    execute(
        """UPDATE users SET full_name = %s, email = %s, college = %s,
                            department = %s, bio = %s
            WHERE user_id = %s""",
        (full_name, email, college, department, bio, user_id),
    )


def update_image(user_id, filename):
    execute("UPDATE users SET profile_image = %s WHERE user_id = %s", (filename, user_id))


def update_password(user_id, password_hash):
    execute("UPDATE users SET password = %s WHERE user_id = %s", (password_hash, user_id))


def departments():
    rows = query("SELECT DISTINCT department FROM users ORDER BY department")
    return [r["department"] for r in rows]


def platform_stats():
    row = query(
        """SELECT (SELECT COUNT(*) FROM users) AS students,
                  (SELECT COUNT(DISTINCT skill_name) FROM skills) AS skills,
                  (SELECT COUNT(*) FROM sessions WHERE status = 'COMPLETED') AS sessions,
                  (SELECT ROUND(AVG(rating), 1) FROM reviews) AS rating""",
        one=True,
    )
    return row
