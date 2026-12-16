from database import execute, query

LEVELS = ["Beginner", "Intermediate", "Advanced", "Expert"]
LEVEL_WEIGHT = {name: i + 1 for i, name in enumerate(LEVELS)}
TYPES = ("TEACH", "LEARN")


def for_user(user_id):
    rows = query(
        """SELECT skill_id, skill_name, skill_type, proficiency_level
             FROM skills WHERE user_id = %s
            ORDER BY FIELD(proficiency_level,'Expert','Advanced','Intermediate','Beginner'),
                     skill_name""",
        (user_id,),
    )
    return {
        "teach": [r for r in rows if r["skill_type"] == "TEACH"],
        "learn": [r for r in rows if r["skill_type"] == "LEARN"],
    }


def for_users(user_ids):
    """Skills for many users at once, keyed by user_id."""
    out = {uid: {"teach": [], "learn": []} for uid in user_ids}
    if not user_ids:
        return out
    marks = ",".join(["%s"] * len(user_ids))
    rows = query(
        f"""SELECT skill_id, user_id, skill_name, skill_type, proficiency_level
              FROM skills WHERE user_id IN ({marks})
             ORDER BY skill_name""",
        tuple(user_ids),
    )
    for r in rows:
        out[r["user_id"]]["teach" if r["skill_type"] == "TEACH" else "learn"].append(r)
    return out


def get(skill_id):
    return query("SELECT * FROM skills WHERE skill_id = %s", (skill_id,), one=True)


def add(user_id, name, skill_type, level):
    skill_id, _ = execute(
        """INSERT INTO skills (user_id, skill_name, skill_type, proficiency_level)
           VALUES (%s, %s, %s, %s)""",
        (user_id, name, skill_type, level),
    )
    return skill_id


def update_level(skill_id, user_id, level):
    _, n = execute(
        "UPDATE skills SET proficiency_level = %s WHERE skill_id = %s AND user_id = %s",
        (level, skill_id, user_id),
    )
    return n


def delete(skill_id, user_id):
    _, n = execute("DELETE FROM skills WHERE skill_id = %s AND user_id = %s", (skill_id, user_id))
    return n


def all_names():
    rows = query(
        """SELECT skill_name, COUNT(*) AS n FROM skills
            GROUP BY skill_name ORDER BY n DESC, skill_name"""
    )
    return [r["skill_name"] for r in rows]


def popular(limit=8):
    return query(
        """SELECT skill_name,
                  SUM(skill_type = 'TEACH') AS teachers,
                  SUM(skill_type = 'LEARN') AS learners
             FROM skills GROUP BY skill_name
            ORDER BY COUNT(*) DESC, skill_name LIMIT %s""",
        (limit,),
    )


def explore(viewer_id, q=None, skill=None, department=None, level=None, sort="rating"):
    """Students other than the viewer, filtered by search, teach-skill,
    department and minimum teaching level."""
    where = ["u.user_id <> %s"]
    params = [viewer_id]

    if q:
        like = f"%{q}%"
        where.append(
            """(u.full_name LIKE %s OR u.college LIKE %s OR u.department LIKE %s
                OR EXISTS (SELECT 1 FROM skills sq WHERE sq.user_id = u.user_id
                           AND sq.skill_name LIKE %s))"""
        )
        params += [like, like, like, like]

    if department:
        where.append("u.department = %s")
        params.append(department)

    if skill or level:
        cond = ["st.user_id = u.user_id", "st.skill_type = 'TEACH'"]
        if skill:
            cond.append("st.skill_name = %s")
            params.append(skill)
        if level:
            allowed = LEVELS[LEVELS.index(level):]
            cond.append("st.proficiency_level IN (" + ",".join(["%s"] * len(allowed)) + ")")
            params += allowed
        where.append("EXISTS (SELECT 1 FROM skills st WHERE " + " AND ".join(cond) + ")")

    order = {
        "rating": "avg_rating DESC, review_count DESC, u.full_name",
        "newest": "u.created_at DESC",
        "name": "u.full_name",
    }.get(sort, "avg_rating DESC, review_count DESC, u.full_name")

    rows = query(
        f"""SELECT u.user_id, u.full_name, u.college, u.department, u.bio,
                   u.profile_image, u.created_at,
                   COALESCE(r.avg_rating, 0) AS avg_rating,
                   COALESCE(r.review_count, 0) AS review_count
              FROM users u
              LEFT JOIN (SELECT reviewed_user_id, AVG(rating) AS avg_rating,
                                COUNT(*) AS review_count
                           FROM reviews GROUP BY reviewed_user_id) r
                     ON r.reviewed_user_id = u.user_id
             WHERE {' AND '.join(where)}
             ORDER BY {order}""",
        tuple(params),
    )
    skills = for_users([r["user_id"] for r in rows])
    for r in rows:
        r["skills"] = skills[r["user_id"]]
    return rows


def compute_matches(user_id):
    """Rank other students by how well their skills fit mine.

    For every other student V:
      teaches_me  = skills I want to learn that V teaches
      learns_mine = skills V wants to learn that I teach
      coverage    = |teaches_me|  / |my learn list|
      reciprocity = |learns_mine| / |V's learn list|
      quality     = average teaching level of teaches_me, scaled 0..1

      match % = 50 if teaches_me   (+ 10 * coverage)
              + 25 if learns_mine  (+  5 * reciprocity)
              + 10 * quality

    A match is "mutual" when both lists are non-empty, so both students
    have something to gain from the exchange.
    """
    mine = for_user(user_id)
    my_learn = {s["skill_name"].lower(): s for s in mine["learn"]}
    my_teach = {s["skill_name"].lower(): s for s in mine["teach"]}
    names = list(set(my_learn) | set(my_teach))
    if not names:
        return [], mine

    marks = ",".join(["%s"] * len(names))
    rows = query(
        f"""SELECT DISTINCT s.user_id FROM skills s
             WHERE s.user_id <> %s AND LOWER(s.skill_name) IN ({marks})""",
        (user_id, *names),
    )
    candidate_ids = [r["user_id"] for r in rows]
    if not candidate_ids:
        return [], mine

    their_skills = for_users(candidate_ids)
    marks = ",".join(["%s"] * len(candidate_ids))
    people = {
        p["user_id"]: p
        for p in query(
            f"""SELECT u.user_id, u.full_name, u.college, u.department, u.bio,
                       u.profile_image,
                       COALESCE(r.avg_rating, 0) AS avg_rating,
                       COALESCE(r.review_count, 0) AS review_count
                  FROM users u
                  LEFT JOIN (SELECT reviewed_user_id, AVG(rating) AS avg_rating,
                                    COUNT(*) AS review_count
                               FROM reviews GROUP BY reviewed_user_id) r
                         ON r.reviewed_user_id = u.user_id
                 WHERE u.user_id IN ({marks})""",
            tuple(candidate_ids),
        )
    }

    results = []
    for uid in candidate_ids:
        theirs = their_skills[uid]
        teaches_me = [s for s in theirs["teach"] if s["skill_name"].lower() in my_learn]
        learns_mine = [s for s in theirs["learn"] if s["skill_name"].lower() in my_teach]
        if not teaches_me and not learns_mine:
            continue
        coverage = len(teaches_me) / len(my_learn) if my_learn else 0
        reciprocity = len(learns_mine) / len(theirs["learn"]) if theirs["learn"] else 0
        quality = (
            sum(LEVEL_WEIGHT[s["proficiency_level"]] for s in teaches_me) / (4 * len(teaches_me))
            if teaches_me else 0
        )
        score = round(
            (50 + 10 * coverage if teaches_me else 0)
            + (25 + 5 * reciprocity if learns_mine else 0)
            + 10 * quality
        )
        person = dict(people[uid])
        person.update(
            skills=theirs,
            teaches_me=teaches_me,
            learns_mine=learns_mine,
            mutual=bool(teaches_me and learns_mine),
            score=min(score, 100),
        )
        results.append(person)

    results.sort(key=lambda p: (p["mutual"], p["score"], p["avg_rating"]), reverse=True)
    return results, mine
