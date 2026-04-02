"""
SQLite-backed enterprise persistence for JARVIS.
"""
import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


class EnterpriseStore:
    """Persist enterprise identity, governance, connector, and forecasting data."""

    def __init__(self, db_path: str = "memory/jarvis_enterprise.db"):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.cursor = self.conn.cursor()
        self._init_database()

    def close(self) -> None:
        """Close the SQLite connection for clean test and process shutdown."""
        try:
            self.conn.close()
        except Exception:
            pass

    def _init_database(self) -> None:
        statements = [
            """
            CREATE TABLE IF NOT EXISTS tenants (
                tenant_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                slug TEXT NOT NULL,
                azure_tenant_id TEXT,
                settings_json TEXT,
                created_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS workspaces (
                workspace_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                name TEXT NOT NULL,
                slug TEXT NOT NULL,
                settings_json TEXT,
                created_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS memberships (
                membership_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                workspace_id TEXT,
                role TEXT NOT NULL,
                email TEXT NOT NULL,
                display_name TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS auth_sessions (
                session_token TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                email TEXT NOT NULL,
                display_name TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                workspace_id TEXT,
                role TEXT NOT NULL,
                provider TEXT NOT NULL,
                access_token TEXT,
                refresh_token TEXT,
                id_token TEXT,
                claims_json TEXT,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS audit_events (
                event_id TEXT PRIMARY KEY,
                tenant_id TEXT,
                workspace_id TEXT,
                user_id TEXT,
                action TEXT NOT NULL,
                resource_type TEXT NOT NULL,
                resource_id TEXT,
                status TEXT NOT NULL,
                message TEXT NOT NULL,
                metadata_json TEXT,
                created_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS connector_states (
                connector_id TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                workspace_id TEXT,
                provider TEXT NOT NULL,
                status TEXT NOT NULL,
                last_sync_at TEXT,
                next_sync_at TEXT,
                checkpoint_json TEXT,
                config_json TEXT,
                error_text TEXT,
                PRIMARY KEY (connector_id, tenant_id, workspace_id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS sync_jobs (
                job_id TEXT PRIMARY KEY,
                connector_id TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                workspace_id TEXT,
                status TEXT NOT NULL,
                started_at TEXT NOT NULL,
                finished_at TEXT,
                summary_json TEXT,
                error_text TEXT
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS ingested_documents (
                document_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                workspace_id TEXT,
                connector_id TEXT,
                source_type TEXT NOT NULL,
                source_id TEXT NOT NULL,
                title TEXT NOT NULL,
                path TEXT,
                checksum TEXT NOT NULL,
                version_tag TEXT NOT NULL,
                metadata_json TEXT,
                content_text TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS forecast_runs (
                forecast_id TEXT PRIMARY KEY,
                tenant_id TEXT,
                workspace_id TEXT,
                profile_id TEXT NOT NULL,
                target_id TEXT NOT NULL,
                target_name TEXT NOT NULL,
                horizon_days INTEGER NOT NULL,
                direction TEXT NOT NULL,
                confidence REAL NOT NULL,
                expected_return_low REAL NOT NULL,
                expected_return_base REAL NOT NULL,
                expected_return_high REAL NOT NULL,
                feature_summary_json TEXT NOT NULL,
                risk_text TEXT NOT NULL,
                backtest_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """,
        ]

        for statement in statements:
            self.cursor.execute(statement)

        indexes = [
            "CREATE INDEX IF NOT EXISTS idx_tenants_slug ON tenants(slug)",
            "CREATE INDEX IF NOT EXISTS idx_workspaces_tenant ON workspaces(tenant_id)",
            "CREATE INDEX IF NOT EXISTS idx_memberships_user ON memberships(user_id)",
            "CREATE INDEX IF NOT EXISTS idx_audit_tenant_created ON audit_events(tenant_id, created_at DESC)",
            "CREATE INDEX IF NOT EXISTS idx_documents_scope ON ingested_documents(tenant_id, workspace_id, updated_at DESC)",
            "CREATE INDEX IF NOT EXISTS idx_forecasts_scope ON forecast_runs(tenant_id, workspace_id, created_at DESC)",
        ]
        for index in indexes:
            self.cursor.execute(index)
        self.conn.commit()

    def now(self) -> str:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    def slugify(self, value: str) -> str:
        return re.sub(r"[^a-z0-9]+", "-", (value or "").strip().lower()).strip("-") or "default"

    def upsert_tenant(
        self,
        name: str,
        *,
        tenant_id: Optional[str] = None,
        slug: Optional[str] = None,
        azure_tenant_id: Optional[str] = None,
        settings: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        tenant_id = tenant_id or f"tenant-{uuid.uuid4().hex[:10]}"
        self.cursor.execute(
            """
            INSERT INTO tenants (tenant_id, name, slug, azure_tenant_id, settings_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(tenant_id) DO UPDATE SET
                name = excluded.name,
                slug = excluded.slug,
                azure_tenant_id = excluded.azure_tenant_id,
                settings_json = excluded.settings_json
            """,
            (
                tenant_id,
                name,
                slug or self.slugify(name),
                azure_tenant_id,
                json.dumps(settings or {}),
                self.now(),
            ),
        )
        self.conn.commit()
        return self.get_tenant(tenant_id) or {}

    def get_tenant(self, tenant_id: str) -> Optional[Dict[str, Any]]:
        self.cursor.execute("SELECT * FROM tenants WHERE tenant_id = ?", (tenant_id,))
        row = self.cursor.fetchone()
        return self._row_to_payload(row) if row else None

    def list_tenants(self) -> List[Dict[str, Any]]:
        self.cursor.execute("SELECT * FROM tenants ORDER BY created_at ASC")
        return [self._row_to_payload(row) for row in self.cursor.fetchall()]

    def ensure_workspace(
        self,
        tenant_id: str,
        name: str = "Default Workspace",
        *,
        workspace_id: Optional[str] = None,
        slug: Optional[str] = None,
        settings: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        workspace_id = workspace_id or f"ws-{uuid.uuid4().hex[:10]}"
        self.cursor.execute(
            """
            INSERT INTO workspaces (workspace_id, tenant_id, name, slug, settings_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(workspace_id) DO UPDATE SET
                name = excluded.name,
                slug = excluded.slug,
                settings_json = excluded.settings_json
            """,
            (
                workspace_id,
                tenant_id,
                name,
                slug or self.slugify(name),
                json.dumps(settings or {}),
                self.now(),
            ),
        )
        self.conn.commit()
        self.cursor.execute("SELECT * FROM workspaces WHERE workspace_id = ?", (workspace_id,))
        return self._row_to_payload(self.cursor.fetchone())

    def list_workspaces(self, tenant_id: str) -> List[Dict[str, Any]]:
        self.cursor.execute("SELECT * FROM workspaces WHERE tenant_id = ? ORDER BY created_at ASC", (tenant_id,))
        return [self._row_to_payload(row) for row in self.cursor.fetchall()]

    def count_memberships_for_tenant(self, tenant_id: str) -> int:
        self.cursor.execute("SELECT COUNT(*) AS count FROM memberships WHERE tenant_id = ?", (tenant_id,))
        row = self.cursor.fetchone()
        return int(row["count"]) if row else 0

    def upsert_membership(
        self,
        *,
        user_id: str,
        tenant_id: str,
        workspace_id: Optional[str],
        role: str,
        email: str,
        display_name: str,
    ) -> Dict[str, Any]:
        membership = self.get_membership(user_id=user_id, tenant_id=tenant_id, workspace_id=workspace_id)
        if membership:
            self.cursor.execute(
                """
                UPDATE memberships
                SET role = ?, email = ?, display_name = ?
                WHERE membership_id = ?
                """,
                (role, email, display_name, membership["membership_id"]),
            )
            self.conn.commit()
            return self.get_membership(user_id=user_id, tenant_id=tenant_id, workspace_id=workspace_id) or {}

        membership_id = f"mbr-{uuid.uuid4().hex[:10]}"
        self.cursor.execute(
            """
            INSERT INTO memberships (membership_id, user_id, tenant_id, workspace_id, role, email, display_name, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (membership_id, user_id, tenant_id, workspace_id, role, email, display_name, self.now()),
        )
        self.conn.commit()
        return self.get_membership(user_id=user_id, tenant_id=tenant_id, workspace_id=workspace_id) or {}

    def get_membership(self, *, user_id: str, tenant_id: str, workspace_id: Optional[str]) -> Optional[Dict[str, Any]]:
        self.cursor.execute(
            """
            SELECT * FROM memberships
            WHERE user_id = ? AND tenant_id = ? AND COALESCE(workspace_id, '') = COALESCE(?, '')
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (user_id, tenant_id, workspace_id),
        )
        row = self.cursor.fetchone()
        return self._row_to_payload(row) if row else None

    def create_session(
        self,
        *,
        user_id: str,
        email: str,
        display_name: str,
        tenant_id: str,
        workspace_id: Optional[str],
        role: str,
        provider: str,
        expires_at: str,
        claims: Optional[Dict[str, Any]] = None,
        access_token: Optional[str] = None,
        refresh_token: Optional[str] = None,
        id_token: Optional[str] = None,
    ) -> Dict[str, Any]:
        session_token = f"sess-{uuid.uuid4().hex}"
        now = self.now()
        self.cursor.execute(
            """
            INSERT INTO auth_sessions (
                session_token, user_id, email, display_name, tenant_id, workspace_id, role, provider,
                access_token, refresh_token, id_token, claims_json, expires_at, created_at, last_seen_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_token,
                user_id,
                email,
                display_name,
                tenant_id,
                workspace_id,
                role,
                provider,
                access_token,
                refresh_token,
                id_token,
                json.dumps(claims or {}),
                expires_at,
                now,
                now,
            ),
        )
        self.conn.commit()
        return self.get_session(session_token) or {}

    def get_session(self, session_token: str) -> Optional[Dict[str, Any]]:
        self.cursor.execute("SELECT * FROM auth_sessions WHERE session_token = ?", (session_token,))
        row = self.cursor.fetchone()
        return self._row_to_payload(row) if row else None

    def touch_session(self, session_token: str) -> Optional[Dict[str, Any]]:
        self.cursor.execute("UPDATE auth_sessions SET last_seen_at = ? WHERE session_token = ?", (self.now(), session_token))
        self.conn.commit()
        return self.get_session(session_token)

    def update_session_scope(self, session_token: str, workspace_id: Optional[str]) -> Optional[Dict[str, Any]]:
        self.cursor.execute(
            "UPDATE auth_sessions SET workspace_id = ?, last_seen_at = ? WHERE session_token = ?",
            (workspace_id, self.now(), session_token),
        )
        self.conn.commit()
        return self.get_session(session_token)

    def add_audit_event(
        self,
        *,
        action: str,
        resource_type: str,
        status: str,
        message: str,
        tenant_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
        user_id: Optional[str] = None,
        resource_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        event_id = f"audit-{uuid.uuid4().hex[:12]}"
        self.cursor.execute(
            """
            INSERT INTO audit_events (event_id, tenant_id, workspace_id, user_id, action, resource_type, resource_id, status, message, metadata_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event_id,
                tenant_id,
                workspace_id,
                user_id,
                action,
                resource_type,
                resource_id,
                status,
                message,
                json.dumps(metadata or {}),
                self.now(),
            ),
        )
        self.conn.commit()
        self.cursor.execute("SELECT * FROM audit_events WHERE event_id = ?", (event_id,))
        return self._row_to_payload(self.cursor.fetchone())

    def list_audit_events(
        self,
        *,
        tenant_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM audit_events WHERE 1=1"
        params: List[Any] = []
        if tenant_id:
            query += " AND tenant_id = ?"
            params.append(tenant_id)
        if workspace_id:
            query += " AND workspace_id = ?"
            params.append(workspace_id)
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        self.cursor.execute(query, params)
        return [self._row_to_payload(row) for row in self.cursor.fetchall()]

    def upsert_connector_state(
        self,
        *,
        connector_id: str,
        tenant_id: str,
        workspace_id: Optional[str],
        provider: str,
        status: str,
        checkpoint: Optional[Dict[str, Any]] = None,
        config: Optional[Dict[str, Any]] = None,
        last_sync_at: Optional[str] = None,
        next_sync_at: Optional[str] = None,
        error_text: Optional[str] = None,
    ) -> Dict[str, Any]:
        self.cursor.execute(
            """
            INSERT INTO connector_states (
                connector_id, tenant_id, workspace_id, provider, status, last_sync_at, next_sync_at, checkpoint_json, config_json, error_text
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(connector_id, tenant_id, workspace_id) DO UPDATE SET
                provider = excluded.provider,
                status = excluded.status,
                last_sync_at = excluded.last_sync_at,
                next_sync_at = excluded.next_sync_at,
                checkpoint_json = excluded.checkpoint_json,
                config_json = excluded.config_json,
                error_text = excluded.error_text
            """,
            (
                connector_id,
                tenant_id,
                workspace_id,
                provider,
                status,
                last_sync_at,
                next_sync_at,
                json.dumps(checkpoint or {}),
                json.dumps(config or {}),
                error_text,
            ),
        )
        self.conn.commit()
        return self.get_connector_state(connector_id=connector_id, tenant_id=tenant_id, workspace_id=workspace_id) or {}

    def get_connector_state(self, *, connector_id: str, tenant_id: str, workspace_id: Optional[str]) -> Optional[Dict[str, Any]]:
        self.cursor.execute(
            """
            SELECT * FROM connector_states
            WHERE connector_id = ? AND tenant_id = ? AND COALESCE(workspace_id, '') = COALESCE(?, '')
            """,
            (connector_id, tenant_id, workspace_id),
        )
        row = self.cursor.fetchone()
        return self._row_to_payload(row) if row else None

    def list_connector_states(self, *, tenant_id: Optional[str] = None, workspace_id: Optional[str] = None) -> List[Dict[str, Any]]:
        query = "SELECT * FROM connector_states WHERE 1=1"
        params: List[Any] = []
        if tenant_id:
            query += " AND tenant_id = ?"
            params.append(tenant_id)
        if workspace_id:
            query += " AND workspace_id = ?"
            params.append(workspace_id)
        query += " ORDER BY connector_id ASC"
        self.cursor.execute(query, params)
        return [self._row_to_payload(row) for row in self.cursor.fetchall()]

    def create_sync_job(self, *, connector_id: str, tenant_id: str, workspace_id: Optional[str], status: str = "running") -> Dict[str, Any]:
        job_id = f"sync-{uuid.uuid4().hex[:12]}"
        self.cursor.execute(
            """
            INSERT INTO sync_jobs (job_id, connector_id, tenant_id, workspace_id, status, started_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (job_id, connector_id, tenant_id, workspace_id, status, self.now()),
        )
        self.conn.commit()
        self.cursor.execute("SELECT * FROM sync_jobs WHERE job_id = ?", (job_id,))
        return self._row_to_payload(self.cursor.fetchone())

    def finish_sync_job(
        self,
        job_id: str,
        *,
        status: str,
        summary: Optional[Dict[str, Any]] = None,
        error_text: Optional[str] = None,
    ) -> Dict[str, Any]:
        self.cursor.execute(
            """
            UPDATE sync_jobs
            SET status = ?, finished_at = ?, summary_json = ?, error_text = ?
            WHERE job_id = ?
            """,
            (status, self.now(), json.dumps(summary or {}), error_text, job_id),
        )
        self.conn.commit()
        self.cursor.execute("SELECT * FROM sync_jobs WHERE job_id = ?", (job_id,))
        return self._row_to_payload(self.cursor.fetchone())

    def upsert_document(
        self,
        *,
        tenant_id: str,
        workspace_id: Optional[str],
        connector_id: Optional[str],
        source_type: str,
        source_id: str,
        title: str,
        path: Optional[str],
        checksum: str,
        version_tag: str,
        metadata: Optional[Dict[str, Any]],
        content_text: str,
    ) -> Dict[str, Any]:
        existing = self.get_document_by_source(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            source_type=source_type,
            source_id=source_id,
        )
        document_id = existing["document_id"] if existing else f"doc-{uuid.uuid4().hex[:12]}"
        now = self.now()
        created_at = existing["created_at"] if existing else now
        self.cursor.execute(
            """
            INSERT INTO ingested_documents (
                document_id, tenant_id, workspace_id, connector_id, source_type, source_id, title, path, checksum, version_tag, metadata_json, content_text, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(document_id) DO UPDATE SET
                connector_id = excluded.connector_id,
                title = excluded.title,
                path = excluded.path,
                checksum = excluded.checksum,
                version_tag = excluded.version_tag,
                metadata_json = excluded.metadata_json,
                content_text = excluded.content_text,
                updated_at = excluded.updated_at
            """,
            (
                document_id,
                tenant_id,
                workspace_id,
                connector_id,
                source_type,
                source_id,
                title,
                path,
                checksum,
                version_tag,
                json.dumps(metadata or {}),
                content_text,
                created_at,
                now,
            ),
        )
        self.conn.commit()
        self.cursor.execute("SELECT * FROM ingested_documents WHERE document_id = ?", (document_id,))
        return self._row_to_payload(self.cursor.fetchone())

    def get_document_by_source(
        self,
        *,
        tenant_id: str,
        workspace_id: Optional[str],
        source_type: str,
        source_id: str,
    ) -> Optional[Dict[str, Any]]:
        self.cursor.execute(
            """
            SELECT * FROM ingested_documents
            WHERE tenant_id = ? AND COALESCE(workspace_id, '') = COALESCE(?, '') AND source_type = ? AND source_id = ?
            LIMIT 1
            """,
            (tenant_id, workspace_id, source_type, source_id),
        )
        row = self.cursor.fetchone()
        return self._row_to_payload(row) if row else None

    def search_documents(self, *, tenant_id: str, workspace_id: Optional[str], query: str, limit: int = 20) -> List[Dict[str, Any]]:
        wildcard = f"%{query}%"
        self.cursor.execute(
            """
            SELECT * FROM ingested_documents
            WHERE tenant_id = ?
              AND COALESCE(workspace_id, '') = COALESCE(?, '')
              AND (title LIKE ? OR content_text LIKE ? OR metadata_json LIKE ?)
            ORDER BY updated_at DESC
            LIMIT ?
            """,
            (tenant_id, workspace_id, wildcard, wildcard, wildcard, limit),
        )
        return [self._row_to_payload(row) for row in self.cursor.fetchall()]

    def list_documents(self, *, tenant_id: str, workspace_id: Optional[str], limit: int = 20) -> List[Dict[str, Any]]:
        self.cursor.execute(
            """
            SELECT * FROM ingested_documents
            WHERE tenant_id = ? AND COALESCE(workspace_id, '') = COALESCE(?, '')
            ORDER BY updated_at DESC
            LIMIT ?
            """,
            (tenant_id, workspace_id, limit),
        )
        return [self._row_to_payload(row) for row in self.cursor.fetchall()]

    def record_forecast(
        self,
        *,
        forecast_id: str,
        tenant_id: Optional[str],
        workspace_id: Optional[str],
        profile_id: str,
        target_id: str,
        target_name: str,
        horizon_days: int,
        direction: str,
        confidence: float,
        expected_return_low: float,
        expected_return_base: float,
        expected_return_high: float,
        feature_summary: List[str],
        risk_text: str,
        backtest: Dict[str, Any],
    ) -> Dict[str, Any]:
        self.cursor.execute(
            """
            INSERT INTO forecast_runs (
                forecast_id, tenant_id, workspace_id, profile_id, target_id, target_name, horizon_days, direction, confidence,
                expected_return_low, expected_return_base, expected_return_high, feature_summary_json, risk_text, backtest_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                forecast_id,
                tenant_id,
                workspace_id,
                profile_id,
                target_id,
                target_name,
                horizon_days,
                direction,
                confidence,
                expected_return_low,
                expected_return_base,
                expected_return_high,
                json.dumps(feature_summary),
                risk_text,
                json.dumps(backtest),
                self.now(),
            ),
        )
        self.conn.commit()
        self.cursor.execute("SELECT * FROM forecast_runs WHERE forecast_id = ?", (forecast_id,))
        return self._row_to_payload(self.cursor.fetchone())

    def list_forecasts(self, *, tenant_id: Optional[str] = None, workspace_id: Optional[str] = None, limit: int = 20) -> List[Dict[str, Any]]:
        query = "SELECT * FROM forecast_runs WHERE 1=1"
        params: List[Any] = []
        if tenant_id:
            query += " AND tenant_id = ?"
            params.append(tenant_id)
        if workspace_id:
            query += " AND workspace_id = ?"
            params.append(workspace_id)
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        self.cursor.execute(query, params)
        return [self._row_to_payload(row) for row in self.cursor.fetchall()]

    def _row_to_payload(self, row: sqlite3.Row) -> Dict[str, Any]:
        payload = dict(row)
        for key in list(payload.keys()):
            if key.endswith("_json") and payload[key]:
                payload[key[:-5]] = json.loads(payload[key])
                del payload[key]
        return payload
