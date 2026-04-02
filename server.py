"""
JARVIS REST API with enterprise identity, connectors, governance, and forecasting.
"""
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from core.enterprise import (
    AzureOIDCService,
    ConnectorSyncService,
    EnterpriseStore,
    FrontendBuildVerifier,
    IndustryForecastingService,
)
from core.enterprise.models import ForecastRequest
from core.enterprise.forecasting import _TARGETS
from core.eval.framework import EnterpriseEvalHarness
from core.platform.capability_registry import CapabilityRegistry
from core.platform.deployment_profiles import get_active_deployment_profile, list_deployment_profiles
from core.platform.knowledge_ingestion import KnowledgeDocument, KnowledgeIngestionService
from core.platform.orchestrator import ExecutiveOpsOrchestrator


logger = logging.getLogger(__name__)

_jarvis_ref: Optional[Any] = None
_eval_harness = EnterpriseEvalHarness()
_store = EnterpriseStore()


def set_jarvis(jarvis: Any) -> None:
    global _jarvis_ref
    _jarvis_ref = jarvis


class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    response: str
    success: bool = True


class OrchestrationRequest(BaseModel):
    message: str
    role_id: Optional[str] = None


class KnowledgeDocumentPayload(BaseModel):
    title: str
    content: str
    domain: str = "general"
    source_id: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    confidence: float = 0.75


class KnowledgeIngestRequest(BaseModel):
    documents: List[KnowledgeDocumentPayload]


class EvalRunRequest(BaseModel):
    suite_id: str = "enterprise_v1"


class AzureLoginRequest(BaseModel):
    redirect_uri: Optional[str] = None
    tenant_hint: Optional[str] = None


class AzureCallbackRequest(BaseModel):
    code: str
    redirect_uri: Optional[str] = None
    mock_email: Optional[str] = None
    mock_name: Optional[str] = None
    mock_tenant_name: Optional[str] = None


class WorkspaceSelectionRequest(BaseModel):
    workspace_id: Optional[str] = None


class ConnectorConnectRequest(BaseModel):
    connector_id: str
    workspace_id: Optional[str] = None
    config: Dict[str, Any] = Field(default_factory=dict)


class ConnectorSyncRequest(BaseModel):
    connector_id: str
    workspace_id: Optional[str] = None
    payload: Dict[str, Any] = Field(default_factory=dict)


class EnterpriseDocumentPayload(BaseModel):
    title: str
    content: str
    source_type: str = "manual"
    source_id: Optional[str] = None
    tags: List[str] = Field(default_factory=list)


class EnterpriseDocumentIngestRequest(BaseModel):
    workspace_id: Optional[str] = None
    documents: List[EnterpriseDocumentPayload]


class ForecastRunRequest(BaseModel):
    target_id: str
    target_name: Optional[str] = None
    horizon_days: int = 30
    workspace_id: Optional[str] = None
    macro_factors: Dict[str, float] = Field(default_factory=dict)
    series: List[float] = Field(default_factory=list)
    benchmark_series: List[float] = Field(default_factory=list)


class ForecastBacktestRequest(BaseModel):
    target_id: str
    horizon_days: int = 30
    series: List[float]
    benchmark_series: List[float] = Field(default_factory=list)


def _registry() -> CapabilityRegistry:
    return CapabilityRegistry(_jarvis_ref)


def _orchestrator() -> ExecutiveOpsOrchestrator:
    return ExecutiveOpsOrchestrator(
        _jarvis_ref,
        deployment_profile=get_active_deployment_profile()["profile_id"],
    )


def _identity_service() -> AzureOIDCService:
    return AzureOIDCService(_store)


def _connector_service() -> ConnectorSyncService:
    memory = getattr(_jarvis_ref, "memory", None) if _jarvis_ref else None
    return ConnectorSyncService(_store, memory_manager=memory)


def _forecast_service() -> IndustryForecastingService:
    return IndustryForecastingService(_store)


def _build_verifier() -> FrontendBuildVerifier:
    project_root = Path(__file__).resolve().parents[2]
    return FrontendBuildVerifier(project_root=str(project_root))


def _runtime_payload() -> Dict[str, Any]:
    runtime = {}
    if _jarvis_ref and hasattr(_jarvis_ref, "llm_chat"):
        llm = getattr(_jarvis_ref, "llm_chat", None)
        provider = getattr(llm, "_provider", None) if llm else None
        model = getattr(llm, "_groq_model", None) if provider == "groq" else getattr(llm, "_model", None)
        runtime = {
            "provider": provider,
            "model": model,
            "voice_enabled": bool(getattr(_jarvis_ref, "listener", None) and getattr(_jarvis_ref, "speaker", None)),
            "code_mode_available": True,
            "industry_forecasting_available": bool(getattr(_jarvis_ref, "industry_forecaster", None)),
        }

    registry = _registry()
    return {
        "service": "JARVIS",
        "connected": bool(_jarvis_ref),
        "deployment_profile": get_active_deployment_profile(),
        "capability_summary": registry.summary(),
        "runtime": runtime,
        "identity_provider": _identity_service().provider_status(),
        "build_verification": _build_verifier().packaging_report(),
    }


def _extract_session_token(request: Request) -> Optional[str]:
    header = request.headers.get("x-jarvis-session")
    if header:
        return header.strip()
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth.split(" ", 1)[1].strip()
    return None


def _get_session(request: Request, *, required: bool = False, roles: Optional[List[str]] = None) -> Optional[Dict[str, Any]]:
    token = _extract_session_token(request)
    session = _identity_service().get_session(token) if token else None
    if required and not session:
        raise HTTPException(status_code=401, detail="Authentication required.")
    if session and roles and session.get("role") not in roles:
        raise HTTPException(status_code=403, detail="Insufficient role for this action.")
    return session


def create_app() -> FastAPI:
    app = FastAPI(title="JARVIS Enterprise API", version="4.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    async def health() -> Dict[str, Any]:
        payload = _runtime_payload()
        payload["status"] = "ok"
        return payload

    @app.post("/api/chat", response_model=ChatResponse)
    async def chat(req: ChatRequest) -> ChatResponse:
        global _jarvis_ref
        if not _jarvis_ref:
            return ChatResponse(response="JARVIS core not connected. Start the main system first.", success=False)
        msg = (req.message or "").strip()
        if not msg:
            return ChatResponse(response="Send a non-empty message.", success=False)
        try:
            response = await _jarvis_ref.process_command(msg)
            return ChatResponse(response=response or "No response.", success=True)
        except Exception as exc:
            logger.exception("Chat error: %s", exc)
            return ChatResponse(response=f"Error: {str(exc)}", success=False)

    @app.get("/api/platform/capabilities")
    async def platform_capabilities() -> Dict[str, Any]:
        registry = _registry()
        return {
            "success": True,
            "capabilities": registry.list_capabilities(),
            "roles": registry.list_role_modes(),
            "summary": registry.summary(),
        }

    @app.get("/api/platform/runtime")
    async def platform_runtime() -> Dict[str, Any]:
        return {"success": True, **_runtime_payload()}

    @app.get("/api/platform/deployment-profile")
    async def deployment_profile() -> Dict[str, Any]:
        return {
            "success": True,
            "active": get_active_deployment_profile(),
            "profiles": list_deployment_profiles(),
        }

    @app.get("/api/platform/build-status")
    async def build_status() -> Dict[str, Any]:
        return {"success": True, **_build_verifier().packaging_report()}

    @app.post("/api/platform/build-verify")
    async def build_verify() -> Dict[str, Any]:
        return _build_verifier().build_frontend()

    @app.post("/api/platform/orchestrate")
    async def orchestrate(req: OrchestrationRequest) -> Dict[str, Any]:
        message = (req.message or "").strip()
        if not message:
            return {"success": False, "error": "Send a non-empty message to orchestrate."}
        plan = _orchestrator().orchestrate(message, role_id=req.role_id)
        return {"success": True, "plan": plan}

    @app.post("/api/platform/ingest")
    async def ingest_knowledge(req: KnowledgeIngestRequest) -> Dict[str, Any]:
        if not _jarvis_ref or not getattr(_jarvis_ref, "memory", None):
            return {"success": False, "error": "JARVIS memory is not available."}

        service = KnowledgeIngestionService(_jarvis_ref.memory)
        documents = [
            KnowledgeDocument(
                title=item.title,
                content=item.content,
                domain=item.domain,
                source_id=item.source_id,
                tags=item.tags,
                confidence=item.confidence,
            )
            for item in req.documents
        ]
        return await service.ingest_documents(documents)

    @app.get("/api/auth/provider-status")
    async def auth_provider_status() -> Dict[str, Any]:
        return {"success": True, "provider_status": _identity_service().provider_status()}

    @app.post("/api/auth/azure/login")
    async def azure_login(req: AzureLoginRequest) -> Dict[str, Any]:
        return _identity_service().build_login_url(
            redirect_uri=req.redirect_uri,
            tenant_hint=req.tenant_hint,
        )

    @app.post("/api/auth/azure/callback")
    async def azure_callback(req: AzureCallbackRequest) -> Dict[str, Any]:
        return await _identity_service().complete_login(
            code=req.code,
            redirect_uri=req.redirect_uri,
            mock_profile={
                "email": req.mock_email or "enterprise.user@example.com",
                "display_name": req.mock_name or "Enterprise User",
                "tenant_name": req.mock_tenant_name or "Enterprise Tenant",
            },
        )

    @app.get("/api/auth/session/me")
    async def auth_session_me(request: Request) -> Dict[str, Any]:
        session = _get_session(request, required=False)
        return {"success": True, "session": session, "provider_status": _identity_service().provider_status()}

    @app.get("/api/tenants/workspaces")
    async def tenant_workspaces(request: Request) -> Dict[str, Any]:
        session = _get_session(request, required=True)
        return {
            "success": True,
            "tenant": _store.get_tenant(session["tenant_id"]),
            "workspaces": _store.list_workspaces(session["tenant_id"]),
        }

    @app.post("/api/tenants/workspaces/select")
    async def tenant_workspace_select(request: Request, req: WorkspaceSelectionRequest) -> Dict[str, Any]:
        session = _get_session(request, required=True)
        result = _identity_service().select_workspace(session["session_token"], req.workspace_id)
        return result

    @app.get("/api/audit/logs")
    async def audit_logs(
        request: Request,
        limit: int = Query(default=50, ge=1, le=200),
    ) -> Dict[str, Any]:
        session = _get_session(request, required=True, roles=["owner", "admin", "operator", "analyst"])
        events = _store.list_audit_events(
            tenant_id=session["tenant_id"],
            workspace_id=session.get("workspace_id"),
            limit=limit,
        )
        return {"success": True, "events": events}

    @app.get("/api/connectors/list")
    async def connectors_list(request: Request) -> Dict[str, Any]:
        session = _get_session(request, required=False)
        tenant_id = session["tenant_id"] if session else None
        workspace_id = session.get("workspace_id") if session else None
        return _connector_service().list_connectors(tenant_id=tenant_id, workspace_id=workspace_id)

    @app.post("/api/connectors/connect")
    async def connectors_connect(request: Request, req: ConnectorConnectRequest) -> Dict[str, Any]:
        session = _get_session(request, required=True, roles=["owner", "admin"])
        return _connector_service().connect_connector(
            connector_id=req.connector_id,
            tenant_id=session["tenant_id"],
            workspace_id=req.workspace_id or session.get("workspace_id"),
            config=req.config,
        )

    @app.post("/api/connectors/sync")
    async def connectors_sync(request: Request, req: ConnectorSyncRequest) -> Dict[str, Any]:
        session = _get_session(request, required=True, roles=["owner", "admin", "operator"])
        return await _connector_service().sync_connector(
            connector_id=req.connector_id,
            tenant_id=session["tenant_id"],
            workspace_id=req.workspace_id or session.get("workspace_id"),
            payload=req.payload,
        )

    @app.get("/api/connectors/status")
    async def connectors_status(request: Request) -> Dict[str, Any]:
        session = _get_session(request, required=True)
        states = _store.list_connector_states(
            tenant_id=session["tenant_id"],
            workspace_id=session.get("workspace_id"),
        )
        return {"success": True, "states": states}

    @app.post("/api/documents/ingest")
    async def documents_ingest(request: Request, req: EnterpriseDocumentIngestRequest) -> Dict[str, Any]:
        session = _get_session(request, required=True, roles=["owner", "admin", "operator"])
        payload = {
            "documents": [
                {
                    "title": item.title,
                    "content": item.content,
                    "source_id": item.source_id or item.title,
                    "tags": item.tags,
                }
                for item in req.documents
            ]
        }
        return await _connector_service().sync_connector(
            connector_id="pdf_local",
            tenant_id=session["tenant_id"],
            workspace_id=req.workspace_id or session.get("workspace_id"),
            payload=payload,
        )

    @app.get("/api/documents/search")
    async def documents_search(request: Request, query: str, limit: int = Query(default=20, ge=1, le=100)) -> Dict[str, Any]:
        session = _get_session(request, required=True)
        return _connector_service().search_documents(
            tenant_id=session["tenant_id"],
            workspace_id=session.get("workspace_id"),
            query=query,
            limit=limit,
        )

    @app.post("/api/forecasts/run")
    async def forecasts_run(request: Request, req: ForecastRunRequest) -> Dict[str, Any]:
        session = _get_session(request, required=False)
        target_name = req.target_name or _TARGETS.get(req.target_id, {}).get("name") or req.target_id
        result = await _forecast_service().run_forecast(
            ForecastRequest(
                target_id=req.target_id,
                target_name=target_name,
                horizon_days=req.horizon_days,
                tenant_id=session["tenant_id"] if session else None,
                workspace_id=req.workspace_id or (session.get("workspace_id") if session else None),
                macro_factors=req.macro_factors,
                series=req.series,
                benchmark_series=req.benchmark_series,
            )
        )
        if session and result.get("success"):
            _store.add_audit_event(
                tenant_id=session["tenant_id"],
                workspace_id=req.workspace_id or session.get("workspace_id"),
                user_id=session["user_id"],
                action="forecast.run",
                resource_type="forecast",
                resource_id=result["forecast"]["forecast_id"],
                status="success",
                message=f"Generated forecast for {req.target_id}.",
                metadata={"horizon_days": req.horizon_days},
            )
        return result

    @app.get("/api/forecasts/history")
    async def forecasts_history(request: Request, limit: int = Query(default=20, ge=1, le=100)) -> Dict[str, Any]:
        session = _get_session(request, required=True)
        return _forecast_service().history(
            tenant_id=session["tenant_id"],
            workspace_id=session.get("workspace_id"),
            limit=limit,
        )

    @app.post("/api/forecasts/backtest")
    async def forecasts_backtest(req: ForecastBacktestRequest) -> Dict[str, Any]:
        report = _forecast_service().backtest(
            target_id=req.target_id,
            series=req.series,
            benchmark_series=req.benchmark_series,
            horizon_days=req.horizon_days,
        )
        return {"success": True, "backtest": report.to_dict(), "profile": _forecast_service().get_profile()}

    @app.get("/api/evals/reference-models")
    async def reference_models() -> Dict[str, Any]:
        profiles = [
            {
                "model_id": profile.model_id,
                "display_name": profile.display_name,
                "overall_score": profile.overall_score,
                "category_scores": profile.category_scores,
                "source_note": profile.source_note,
            }
            for profile in _eval_harness.reference_profiles()
        ]
        return {"success": True, "reference_models": profiles}

    @app.post("/api/evals/run")
    async def run_evals(request: Request, req: EvalRunRequest) -> Dict[str, Any]:
        suite = _eval_harness.default_suite()
        if req.suite_id != suite.suite_id:
            return {
                "success": False,
                "error": f"Unknown eval suite '{req.suite_id}'. Available suite: {suite.suite_id}",
            }
        report = await _eval_harness.run_suite(_jarvis_ref, suite=suite)
        session = _get_session(request, required=False)
        if session:
            _store.add_audit_event(
                tenant_id=session["tenant_id"],
                workspace_id=session.get("workspace_id"),
                user_id=session["user_id"],
                action="eval.run",
                resource_type="eval_suite",
                resource_id=report["run_id"],
                status="success",
                message="Ran the enterprise evaluation suite.",
                metadata={"suite_id": req.suite_id, "overall_score": report["scorecard"]["overall_score"]},
            )
        report["success"] = True
        return report

    @app.get("/api/evals/report/{run_id}")
    async def eval_report(run_id: str) -> Dict[str, Any]:
        report = _eval_harness.get_report(run_id)
        if not report:
            return {"success": False, "error": f"No eval report found for {run_id}"}
        report["success"] = True
        return report

    return app
