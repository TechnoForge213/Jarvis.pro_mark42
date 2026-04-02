"""
Enterprise connector registry and sync services.
"""
import asyncio
import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.enterprise.models import ConnectorSpec
from core.enterprise.store import EnterpriseStore


class ConnectorRegistry:
    """Describe the connector surfaces available to the enterprise platform."""

    def __init__(self):
        self._specs = [
            ConnectorSpec(
                connector_id="pdf_local",
                provider="local",
                name="PDF and Local Documents",
                category="documents",
                maturity="production",
                description="Ingest PDFs, text files, markdown, and local reports into tenant-scoped knowledge.",
                supports_scheduling=True,
                supports_incremental_sync=True,
            ),
            ConnectorSpec(
                connector_id="microsoft_outlook",
                provider="microsoft",
                name="Microsoft Outlook",
                category="communications",
                maturity="beta",
                description="Sync Outlook email messages through Microsoft Graph-backed workflows.",
                supports_scheduling=True,
                supports_incremental_sync=True,
            ),
            ConnectorSpec(
                connector_id="microsoft_sharepoint",
                provider="microsoft",
                name="SharePoint and OneDrive",
                category="documents",
                maturity="beta",
                description="Sync SharePoint libraries and OneDrive-style enterprise document spaces.",
                supports_scheduling=True,
                supports_incremental_sync=True,
            ),
            ConnectorSpec(
                connector_id="notion",
                provider="notion",
                name="Notion",
                category="knowledge",
                maturity="planned",
                description="Planned provider-extensible connector for Notion workspaces.",
                supports_scheduling=True,
                supports_incremental_sync=True,
                status="planned",
            ),
            ConnectorSpec(
                connector_id="google_drive",
                provider="google",
                name="Google Drive",
                category="documents",
                maturity="planned",
                description="Planned provider-extensible connector for Google Drive documents.",
                supports_scheduling=True,
                supports_incremental_sync=True,
                status="planned",
            ),
            ConnectorSpec(
                connector_id="slack",
                provider="slack",
                name="Slack",
                category="communications",
                maturity="planned",
                description="Planned provider-extensible connector for Slack channels and files.",
                supports_scheduling=True,
                supports_incremental_sync=True,
                status="planned",
            ),
        ]

    def list_specs(self) -> List[Dict[str, Any]]:
        return [item.to_dict() for item in self._specs]

    def get(self, connector_id: str) -> Optional[ConnectorSpec]:
        for spec in self._specs:
            if spec.connector_id == connector_id:
                return spec
        return None


class ConnectorSyncService:
    """Connectors, document ingestion, and searchable enterprise knowledge."""

    def __init__(self, store: EnterpriseStore, memory_manager: Optional[Any] = None):
        self.store = store
        self.memory = memory_manager
        self.registry = ConnectorRegistry()

    def list_connectors(self, *, tenant_id: Optional[str] = None, workspace_id: Optional[str] = None) -> Dict[str, Any]:
        states = self.store.list_connector_states(tenant_id=tenant_id, workspace_id=workspace_id)
        state_map = {
            (item["connector_id"], item["tenant_id"], item.get("workspace_id")): item
            for item in states
        }
        payload = []
        for spec in self.registry.list_specs():
            state = None
            if tenant_id:
                state = state_map.get((spec["connector_id"], tenant_id, workspace_id))
            payload.append({**spec, "state": state})
        return {"success": True, "connectors": payload}

    def connect_connector(
        self,
        *,
        connector_id: str,
        tenant_id: str,
        workspace_id: Optional[str],
        config: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        spec = self.registry.get(connector_id)
        if not spec:
            return {"success": False, "error": f"Unknown connector {connector_id}"}
        next_sync_at = (datetime.now(timezone.utc) + timedelta(minutes=int((config or {}).get("schedule_minutes", 60)))).isoformat().replace("+00:00", "Z")
        state = self.store.upsert_connector_state(
            connector_id=connector_id,
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            provider=spec.provider,
            status="connected" if spec.status != "planned" else "planned",
            config=config or {},
            checkpoint={},
            next_sync_at=next_sync_at,
        )
        self.store.add_audit_event(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            action="connector.connect",
            resource_type="connector",
            resource_id=connector_id,
            status="success",
            message=f"Configured connector {connector_id}.",
            metadata={"provider": spec.provider},
        )
        return {"success": True, "connector": spec.to_dict(), "state": state}

    async def sync_connector(
        self,
        *,
        connector_id: str,
        tenant_id: str,
        workspace_id: Optional[str],
        payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        spec = self.registry.get(connector_id)
        if not spec:
            return {"success": False, "error": f"Unknown connector {connector_id}"}
        job = self.store.create_sync_job(connector_id=connector_id, tenant_id=tenant_id, workspace_id=workspace_id)
        state = self.store.get_connector_state(connector_id=connector_id, tenant_id=tenant_id, workspace_id=workspace_id) or {}
        config = dict(state.get("config", {}))
        if payload:
            config.update(payload)

        try:
            if connector_id == "pdf_local":
                result = await self._sync_local_documents(
                    tenant_id=tenant_id,
                    workspace_id=workspace_id,
                    connector_id=connector_id,
                    config=config,
                )
            elif connector_id == "microsoft_outlook":
                result = await self._sync_outlook_messages(
                    tenant_id=tenant_id,
                    workspace_id=workspace_id,
                    connector_id=connector_id,
                    config=config,
                )
            elif connector_id == "microsoft_sharepoint":
                result = await self._sync_sharepoint_documents(
                    tenant_id=tenant_id,
                    workspace_id=workspace_id,
                    connector_id=connector_id,
                    config=config,
                )
            else:
                return {"success": False, "error": f"{connector_id} is planned but not yet available in this phase."}

            finished = self.store.finish_sync_job(job["job_id"], status="completed", summary=result)
            checkpoint = {
                "last_sync_at": finished.get("finished_at"),
                "documents_ingested": result.get("documents_ingested", 0),
            }
            next_sync_at = (datetime.now(timezone.utc) + timedelta(minutes=int(config.get("schedule_minutes", 60)))).isoformat().replace("+00:00", "Z")
            updated_state = self.store.upsert_connector_state(
                connector_id=connector_id,
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                provider=spec.provider,
                status="ready",
                config=config,
                checkpoint=checkpoint,
                last_sync_at=finished.get("finished_at"),
                next_sync_at=next_sync_at,
            )
            self.store.add_audit_event(
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                action="connector.sync",
                resource_type="connector",
                resource_id=connector_id,
                status="success",
                message=f"Completed sync for {connector_id}.",
                metadata={"job_id": job["job_id"], "documents_ingested": result.get("documents_ingested", 0)},
            )
            return {"success": True, "job": finished, "state": updated_state, "result": result}
        except Exception as exc:
            finished = self.store.finish_sync_job(job["job_id"], status="failed", error_text=str(exc))
            self.store.upsert_connector_state(
                connector_id=connector_id,
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                provider=spec.provider,
                status="error",
                config=config,
                checkpoint=state.get("checkpoint", {}),
                last_sync_at=state.get("last_sync_at"),
                next_sync_at=state.get("next_sync_at"),
                error_text=str(exc),
            )
            self.store.add_audit_event(
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                action="connector.sync",
                resource_type="connector",
                resource_id=connector_id,
                status="failed",
                message=f"Sync failed for {connector_id}.",
                metadata={"job_id": job["job_id"], "error": str(exc)},
            )
            return {"success": False, "job": finished, "error": str(exc)}

    def search_documents(
        self,
        *,
        tenant_id: str,
        workspace_id: Optional[str],
        query: str,
        limit: int = 20,
    ) -> Dict[str, Any]:
        matches = self.store.search_documents(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            query=query,
            limit=limit,
        )
        return {"success": True, "matches": matches, "count": len(matches)}

    async def _sync_local_documents(
        self,
        *,
        tenant_id: str,
        workspace_id: Optional[str],
        connector_id: str,
        config: Dict[str, Any],
    ) -> Dict[str, Any]:
        paths = list(config.get("paths") or [])
        inline_documents = list(config.get("documents") or [])
        ingested = 0
        records: List[Dict[str, Any]] = []

        for entry in paths:
            path = Path(entry)
            if not path.exists():
                continue
            text = await asyncio.to_thread(self._extract_text_from_path, path)
            if not text.strip():
                continue
            doc = await self._persist_document(
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                connector_id=connector_id,
                source_type="file",
                source_id=str(path.resolve()),
                title=path.name,
                path=str(path.resolve()),
                content_text=text,
                metadata={"kind": "local_file", "extension": path.suffix.lower()},
            )
            ingested += 1
            records.append(doc)

        for index, entry in enumerate(inline_documents, start=1):
            text = str(entry.get("content", "")).strip()
            if not text:
                continue
            title = entry.get("title") or f"Inline Document {index}"
            doc = await self._persist_document(
                tenant_id=tenant_id,
                workspace_id=workspace_id,
                connector_id=connector_id,
                source_type="inline_document",
                source_id=entry.get("source_id") or f"inline-{index}",
                title=title,
                path=None,
                content_text=text,
                metadata={"kind": "inline_document", "tags": entry.get("tags", [])},
            )
            ingested += 1
            records.append(doc)

        return {"documents_ingested": ingested, "documents": records}

    async def _sync_outlook_messages(
        self,
        *,
        tenant_id: str,
        workspace_id: Optional[str],
        connector_id: str,
        config: Dict[str, Any],
    ) -> Dict[str, Any]:
        messages = config.get("mock_messages") or []
        if not messages:
            raise RuntimeError(
                "Outlook sync requires Microsoft Graph credentials or mock_messages during this phase."
            )
        return await self._sync_records(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            connector_id=connector_id,
            records=messages,
            source_type="outlook_message",
            title_key="subject",
            body_key="body",
            metadata_keys=["from", "received_at"],
        )

    async def _sync_sharepoint_documents(
        self,
        *,
        tenant_id: str,
        workspace_id: Optional[str],
        connector_id: str,
        config: Dict[str, Any],
    ) -> Dict[str, Any]:
        documents = config.get("mock_documents") or []
        if not documents:
            raise RuntimeError(
                "SharePoint sync requires Microsoft Graph document metadata or mock_documents during this phase."
            )
        return await self._sync_records(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            connector_id=connector_id,
            records=documents,
            source_type="sharepoint_document",
            title_key="title",
            body_key="content",
            metadata_keys=["site_id", "drive_id", "path"],
        )

    async def _sync_records(
        self,
        *,
        tenant_id: str,
        workspace_id: Optional[str],
        connector_id: str,
        records: List[Dict[str, Any]],
        source_type: str,
        title_key: str,
        body_key: str,
        metadata_keys: List[str],
    ) -> Dict[str, Any]:
        ingested = 0
        saved: List[Dict[str, Any]] = []
        for record in records:
            content_text = str(record.get(body_key, "")).strip()
            if not content_text:
                continue
            title = record.get(title_key) or "Enterprise Document"
            source_id = record.get("document_id") or record.get("message_id") or hashlib.sha1(title.encode("utf-8")).hexdigest()[:12]
            metadata = {key: record.get(key) for key in metadata_keys if record.get(key) is not None}
            path = record.get("path")
            saved.append(
                await self._persist_document(
                    tenant_id=tenant_id,
                    workspace_id=workspace_id,
                    connector_id=connector_id,
                    source_type=source_type,
                    source_id=source_id,
                    title=title,
                    path=path,
                    content_text=content_text,
                    metadata=metadata,
                )
            )
            ingested += 1
        return {"documents_ingested": ingested, "documents": saved}

    async def _persist_document(
        self,
        *,
        tenant_id: str,
        workspace_id: Optional[str],
        connector_id: str,
        source_type: str,
        source_id: str,
        title: str,
        path: Optional[str],
        content_text: str,
        metadata: Dict[str, Any],
    ) -> Dict[str, Any]:
        checksum = hashlib.sha256(content_text.encode("utf-8")).hexdigest()
        document = self.store.upsert_document(
            tenant_id=tenant_id,
            workspace_id=workspace_id,
            connector_id=connector_id,
            source_type=source_type,
            source_id=source_id,
            title=title,
            path=path,
            checksum=checksum,
            version_tag=checksum[:12],
            metadata=metadata,
            content_text=content_text,
        )
        if self.memory:
            for index, chunk in enumerate(self._chunk_text(content_text), start=1):
                topic = title if index == 1 else f"{title} - part {index}"
                await self.memory.store_knowledge(
                    topic=topic,
                    information=chunk,
                    source=f"connector:{connector_id}",
                    confidence=0.78,
                    tenant_id=tenant_id,
                    workspace_id=workspace_id,
                    metadata={"document_id": document["document_id"], **metadata},
                )
        return document

    def _extract_text_from_path(self, path: Path) -> str:
        suffix = path.suffix.lower()
        if suffix in {".txt", ".md", ".json", ".csv", ".py"}:
            return path.read_text(encoding="utf-8", errors="replace")
        if suffix == ".pdf":
            try:
                from pypdf import PdfReader
            except ImportError:
                return ""
            reader = PdfReader(str(path))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        return ""

    def _chunk_text(self, content_text: str, max_chars: int = 500) -> List[str]:
        blocks = [block.strip() for block in content_text.split("\n\n") if block.strip()]
        if not blocks:
            return [content_text.strip()]
        chunks: List[str] = []
        current = ""
        for block in blocks:
            candidate = block if not current else f"{current}\n\n{block}"
            if len(candidate) > max_chars and current:
                chunks.append(current.strip())
                current = block
            else:
                current = candidate
        if current.strip():
            chunks.append(current.strip())
        return chunks
