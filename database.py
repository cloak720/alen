"""MySQL connection handling and small query helpers.

Every route gets one pooled connection per request (stored on flask.g),
and the connection goes back to the pool when the request ends.
All helpers take parameters separately so values are never pasted
into SQL strings.
"""
from contextlib import contextmanager

import mysql.connector
from mysql.connector import errorcode, pooling
from flask import current_app, g

DBError = mysql.connector.Error
IntegrityError = mysql.connector.IntegrityError

_pool = None


def _get_pool():
    global _pool
    if _pool is None:
        cfg = current_app.config
        _pool = pooling.MySQLConnectionPool(
            pool_name="skillswap",
            pool_size=cfg["DB_POOL_SIZE"],
            host=cfg["DB_HOST"],
            port=cfg["DB_PORT"],
            user=cfg["DB_USER"],
            password=cfg["DB_PASSWORD"],
            database=cfg["DB_NAME"],
            charset="utf8mb4",
            collation="utf8mb4_unicode_ci",
            autocommit=True,
        )
    return _pool


def get_db():
    if "db" not in g:
        g.db = _get_pool().get_connection()
    return g.db


def close_db(exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        try:
            if conn.in_transaction:
                conn.rollback()
        finally:
            conn.close()


def init_app(app):
    app.teardown_appcontext(close_db)


def query(sql, params=(), one=False):
    cur = get_db().cursor(dictionary=True)
    try:
        cur.execute(sql, params)
        rows = cur.fetchall()
    finally:
        cur.close()
    if one:
        return rows[0] if rows else None
    return rows


def scalar(sql, params=()):
    cur = get_db().cursor()
    try:
        cur.execute(sql, params)
        row = cur.fetchone()
    finally:
        cur.close()
    return row[0] if row else None


def execute(sql, params=()):
    """Run one write statement. Returns (lastrowid, rowcount)."""
    cur = get_db().cursor()
    try:
        cur.execute(sql, params)
        return cur.lastrowid, cur.rowcount
    finally:
        cur.close()


@contextmanager
def transaction():
    """Group several statements so they succeed or fail together."""
    conn = get_db()
    conn.start_transaction()
    cur = conn.cursor(dictionary=True)
    try:
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


def is_duplicate(err):
    return getattr(err, "errno", None) == errorcode.ER_DUP_ENTRY


def trigger_message(err):
    """Message raised by one of the SIGNAL statements in schema.sql, if any."""
    if getattr(err, "sqlstate", None) == "45000":
        return getattr(err, "msg", None)
    return None
