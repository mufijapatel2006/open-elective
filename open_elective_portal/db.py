from contextlib import contextmanager
from datetime import datetime
import os
import re
import sqlite3
import time

from flask import current_app, g
import mysql.connector
from mysql.connector import errors as mysql_errors, pooling

_POOL = None

DBIntegrityError = (mysql.connector.IntegrityError, sqlite3.IntegrityError)
DBOperationalError = (mysql.connector.OperationalError, sqlite3.OperationalError)
DBError = (mysql.connector.Error, sqlite3.Error)

_FOR_UPDATE_RE = re.compile(r"\s+FOR\s+UPDATE\s*$", re.IGNORECASE)


def _adapt_datetime(val):
    return val.strftime("%Y-%m-%d %H:%M:%S")


def _convert_datetime(raw):
    text = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw)
    text = text.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return text


sqlite3.register_adapter(datetime, _adapt_datetime)
sqlite3.register_converter("DATETIME", _convert_datetime)
sqlite3.register_converter("TIMESTAMP", _convert_datetime)


def get_db_engine(app=None):
    target = app or current_app
    return (target.config.get("DB_ENGINE") or "mysql").strip().lower()


class _SqliteCursorWrapper:
    def __init__(self, cursor, dictionary=False):
        self._cursor = cursor
        self._dictionary = dictionary

    def execute(self, query, params=()):
        translated = _FOR_UPDATE_RE.sub("", query.strip()).replace("%s", "?")
        return self._cursor.execute(translated, params or ())

    def fetchone(self):
        row = self._cursor.fetchone()
        if row is None:
            return None
        return dict(row) if self._dictionary else row

    def fetchall(self):
        rows = self._cursor.fetchall()
        if self._dictionary:
            return [dict(r) for r in rows]
        return rows

    @property
    def lastrowid(self):
        return self._cursor.lastrowid

    @property
    def rowcount(self):
        return self._cursor.rowcount

    def close(self):
        self._cursor.close()


class _SqliteConnectionWrapper:
    def __init__(self, raw_conn):
        self._conn = raw_conn

    @property
    def in_transaction(self):
        return self._conn.in_transaction

    def is_connected(self):
        return True

    def start_transaction(self, **_kwargs):
        if not self._conn.in_transaction:
            self._conn.execute("BEGIN IMMEDIATE")

    def cursor(self, dictionary=False):
        return _SqliteCursorWrapper(self._conn.cursor(), dictionary=dictionary)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()


def init_db_pool(app):
    """Initialize the MySQL connection pool once (no-op for SQLite)."""
    global _POOL
    if get_db_engine(app) == "sqlite":
        return None
    if _POOL is not None:
        return _POOL

    _POOL = pooling.MySQLConnectionPool(
        pool_name="oe_portal_pool",
        pool_size=app.config.get("MYSQL_POOL_SIZE", 10),
        pool_reset_session=True,
        host=app.config["MYSQL_HOST"],
        port=app.config["MYSQL_PORT"],
        user=app.config["MYSQL_USER"],
        password=app.config["MYSQL_PASSWORD"],
        database=app.config["MYSQL_DATABASE"],
        charset="utf8mb4",
        use_unicode=True,
        autocommit=False,
    )
    return _POOL


def _open_sqlite_connection(app):
    db_path = app.config.get("SQLITE_PATH", "open_elective.db")
    if db_path != ":memory:":
        parent = os.path.dirname(os.path.abspath(db_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
    raw_conn = sqlite3.connect(
        db_path,
        timeout=15.0,
        detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES,
        isolation_level=None,
    )
    raw_conn.row_factory = sqlite3.Row
    raw_conn.execute("PRAGMA foreign_keys = ON")
    raw_conn.execute("PRAGMA journal_mode = WAL")
    raw_conn.execute("PRAGMA busy_timeout = 10000")
    raw_conn.execute("PRAGMA synchronous = NORMAL")
    return _SqliteConnectionWrapper(raw_conn)


def get_db_connection():
    """Return a request-scoped database connection (MySQL pool or SQLite)."""
    if "db_conn" not in g:
        if get_db_engine() == "sqlite":
            g.db_conn = _open_sqlite_connection(current_app)
            return g.db_conn

        pool = init_db_pool(current_app)
        last_err = None
        for attempt in range(6):
            try:
                conn = pool.get_connection()
                conn.ping(reconnect=True, attempts=2, delay=0)
                g.db_conn = conn
                return conn
            except mysql_errors.PoolError as err:
                last_err = err
                time.sleep(0.05 * (attempt + 1))
        raise last_err
    return g.db_conn


def close_db_connection(_error=None):
    """Roll back any uncommitted read snapshot and close/return the connection."""
    conn = g.pop("db_conn", None)
    if conn is not None and conn.is_connected():
        try:
            if conn.in_transaction:
                conn.rollback()
        except Exception:
            pass
        conn.close()


@contextmanager
def transaction():
    """
    Provide an explicit transaction:
    - MySQL: REPEATABLE READ + FOR UPDATE row locks
    - SQLite: BEGIN IMMEDIATE serialized write lock
    """
    conn = get_db_connection()
    try:
        if not conn.in_transaction:
            conn.start_transaction(isolation_level="REPEATABLE READ")
        yield conn
        conn.commit()
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise


def fetch_one(query, params=None):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(query, params or ())
        return cursor.fetchone()
    finally:
        cursor.close()


def fetch_all(query, params=None):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(query, params or ())
        return cursor.fetchall()
    finally:
        cursor.close()


def execute_query(query, params=None, commit=True):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(query, params or ())
        last_id = cursor.lastrowid
        rowcount = cursor.rowcount
        if commit:
            conn.commit()
        return {"lastrowid": last_id, "rowcount": rowcount}
    except Exception:
        if commit and conn.in_transaction:
            conn.rollback()
        raise
    finally:
        cursor.close()
