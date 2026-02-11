import psycopg2
from psycopg2 import pool, extras
from contextlib import contextmanager
from config.settings import settings


class PostgresClient:
    _pool = None

    @classmethod
    def get_pool(cls):
        if cls._pool is None or cls._pool.closed:
            conn_kwargs = dict(
                minconn=1,
                maxconn=10,
                host=settings.POSTGRES_HOST,
                port=settings.POSTGRES_PORT,
                database=settings.POSTGRES_DB,
                user=settings.POSTGRES_USER,
                password=settings.POSTGRES_PASSWORD,
                sslmode=settings.POSTGRES_SSLMODE,
            )
            if settings.POSTGRES_SSLROOTCERT:
                conn_kwargs["sslrootcert"] = settings.POSTGRES_SSLROOTCERT
            cls._pool = pool.ThreadedConnectionPool(**conn_kwargs)
        return cls._pool

    @classmethod
    @contextmanager
    def get_conn(cls):
        p = cls.get_pool()
        conn = p.getconn()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            p.putconn(conn)

    @classmethod
    def execute(cls, query: str, params=None):
        with cls.get_conn() as conn:
            with conn.cursor(cursor_factory=extras.RealDictCursor) as cur:
                cur.execute(query, params)
                if cur.description:
                    return cur.fetchall()
                return None

    @classmethod
    def execute_returning(cls, query: str, params=None):
        with cls.get_conn() as conn:
            with conn.cursor(cursor_factory=extras.RealDictCursor) as cur:
                cur.execute(query, params)
                if cur.description:
                    return cur.fetchone()
                return None

    @classmethod
    def test_connection(cls) -> bool:
        try:
            result = cls.execute("SELECT version();")
            return result is not None
        except Exception:
            return False

    @classmethod
    def close(cls):
        if cls._pool and not cls._pool.closed:
            cls._pool.closeall()
