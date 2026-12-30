from typing import Any
import psycopg2
from psycopg2.extras import RealDictCursor
from src.config import get_settings


class PostgresConnector:
    """Plug-and-play, strictly read-only connector for any PostgreSQL database."""

    def __init__(self, dsn: str | None = None):
        settings = get_settings()
        self.dsn = dsn or settings.pg_dsn

    def _connect(self):
        # Force read-only at the driver/session level as a second safety net
        conn = psycopg2.connect(
            self.dsn,
            options="-c default_transaction_read_only=on -c statement_timeout=5000",
        )
        conn.set_session(readonly=True, autocommit=True)
        return conn

    def run_diagnostic(self, sql: str) -> list[dict[str, Any]]:
        """Executes a safe, read-only diagnostic query against system views."""
        with self._connect() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(sql)
                return [dict(row) for row in cur.fetchall()]

    def get_health_snapshot(self) -> dict[str, Any]:
        """Collects standard metrics present in every PostgreSQL instance."""
        active_sessions = self.run_diagnostic("""
            SELECT pid, usename, state, wait_event_type, wait_event,
                   EXTRACT(EPOCH FROM (now() - query_start))::int AS duration_sec,
                   LEFT(query, 120) AS query
            FROM pg_stat_activity
            WHERE datname = current_database()
              AND pid <> pg_backend_pid()
              AND state IS NOT NULL
            ORDER BY duration_sec DESC NULLS LAST
            LIMIT 10;
        """)

        blocked_locks = self.run_diagnostic("""
            SELECT blocked.pid AS blocked_pid,
                   pg_blocking_pids(blocked.pid) AS blocking_pids,
                   LEFT(blocked.query, 100) AS blocked_query
            FROM pg_stat_activity AS blocked
            WHERE cardinality(pg_blocking_pids(blocked.pid)) > 0
            LIMIT 10;
        """)

        connection_usage = self.run_diagnostic("""
            SELECT count(*) AS used_connections,
                   current_setting('max_connections')::int AS max_connections
            FROM pg_stat_activity;
        """)

        return {
            "connections": connection_usage[0] if connection_usage else {},
            "active_sessions": active_sessions,
            "blocked_locks": blocked_locks,
        }

    def test_connection(self) -> dict[str, Any]:
        """Verifies connectivity and returns Postgres version + current DB."""
        row = self.run_diagnostic(
            "SELECT current_database() AS db, current_user AS user, version();"
        )[0]
        return row