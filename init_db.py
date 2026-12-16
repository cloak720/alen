"""Create the database, tables, triggers and sample data.

Usage:
    python init_db.py              # schema + sample data
    python init_db.py --no-sample  # schema only
"""
import os
import re
import sys

import mysql.connector

from config import BASE_DIR, Config


def split_sql(text):
    """Split a .sql file into statements, honouring DELIMITER blocks."""
    statements, buf, delimiter = [], [], ";"
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.upper().startswith("DELIMITER"):
            delimiter = stripped.split()[1]
            continue
        if not buf and (not stripped or stripped.startswith("--")):
            continue
        buf.append(line)
        if stripped.endswith(delimiter):
            stmt = "\n".join(buf).rstrip()
            stmt = stmt[: -len(delimiter)].strip()
            if stmt:
                statements.append(stmt)
            buf = []
    if "".join(buf).strip():
        statements.append("\n".join(buf).strip())
    return statements


def run_file(cur, filename):
    path = os.path.join(BASE_DIR, filename)
    with open(path, encoding="utf-8") as fh:
        sql = fh.read()
    if Config.DB_NAME != "skill_exchange":
        sql = re.sub(r"\bskill_exchange\b", Config.DB_NAME, sql)
    count = 0
    for stmt in split_sql(sql):
        cur.execute(stmt)
        if cur.with_rows:
            cur.fetchall()
        count += 1
    print(f"  {filename}: {count} statements")


def main():
    with_sample = "--no-sample" not in sys.argv
    print(f"Connecting to MySQL at {Config.DB_HOST}:{Config.DB_PORT} as {Config.DB_USER} ...")
    try:
        conn = mysql.connector.connect(
            host=Config.DB_HOST,
            port=Config.DB_PORT,
            user=Config.DB_USER,
            password=Config.DB_PASSWORD,
            autocommit=True,
        )
    except mysql.connector.Error as err:
        print(f"Could not connect: {err.msg}")
        print("Check DB_HOST, DB_PORT, DB_USER and DB_PASSWORD in your .env file.")
        sys.exit(1)

    cur = conn.cursor()
    try:
        run_file(cur, "schema.sql")
        if with_sample:
            run_file(cur, "sample_data.sql")
    except mysql.connector.Error as err:
        print(f"MySQL error: {err}")
        sys.exit(1)
    finally:
        cur.close()
        conn.close()

    print(f"Database '{Config.DB_NAME}' is ready.")
    if with_sample:
        print("Sample login: aarav@skillswap.demo / Demo@123")


if __name__ == "__main__":
    main()
