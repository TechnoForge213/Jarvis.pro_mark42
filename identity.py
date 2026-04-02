"""
Azure-first OIDC identity service for JARVIS enterprise sessions.
"""
import base64
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
from urllib.parse import urlencode

from core.enterprise.store import EnterpriseStore

try:
    import httpx
except ImportError:  # pragma: no cover
    httpx = None  # type: ignore


class AzureOIDCService:
    """Azure AD / OIDC service with a test-friendly mock mode."""

    def __init__(self, store: EnterpriseStore):
        self.store = store
        self.authority = os.getenv("AZURE_OIDC_AUTHORITY", "").strip()
        self.client_id = os.getenv("AZURE_OIDC_CLIENT_ID", "").strip()
        self.client_secret = os.getenv("AZURE_OIDC_CLIENT_SECRET", "").strip()
        self.azure_tenant_id = os.getenv("AZURE_OIDC_TENANT_ID", "").strip()
        self.redirect_uri = os.getenv(
            "AZURE_OIDC_REDIRECT_URI",
            "http://localhost:8000/api/auth/azure/callback",
        ).strip()
        self.scope = os.getenv(
            "AZURE_OIDC_SCOPE",
            "openid profile email offline_access User.Read",
        ).strip()
        self.mock_mode = os.getenv("JARVIS_ALLOW_MOCK_SSO", "1").strip().lower() in {
            "1",
            "true",
            "yes",
            "y",
            "on",
        }

    def provider_status(self) -> Dict[str, Any]:
        configured = bool(
            self.client_id and self.client_secret and (self.authority or self.azure_tenant_id)
        )
        authority = self.authority or (
            f"https://login.microsoftonline.com/{self.azure_tenant_id}/oauth2/v2.0"
            if self.azure_tenant_id
            else ""
        )
        return {
            "provider": "azure-oidc",
            "configured": configured,
            "mock_mode": self.mock_mode,
            "authority": authority or None,
            "redirect_uri": self.redirect_uri,
            "scope": self.scope,
            "client_id_present": bool(self.client_id),
            "tenant_id_present": bool(self.azure_tenant_id),
        }

    def build_login_url(
        self,
        *,
        redirect_uri: Optional[str] = None,
        tenant_hint: Optional[str] = None,
    ) -> Dict[str, Any]:
        status = self.provider_status()
        state = secrets.token_urlsafe(24)
        redirect = redirect_uri or self.redirect_uri
        if not status["configured"]:
            if self.mock_mode:
                return {
                    "success": True,
                    "auth_url": f"mock://azure-oidc?state={state}",
                    "state": state,
                    "provider_status": status,
                }
            return {
                "success": False,
                "error": (
                    "Azure OIDC is not configured. Set AZURE_OIDC_CLIENT_ID, "
                    "AZURE_OIDC_CLIENT_SECRET, and AZURE_OIDC_TENANT_ID."
                ),
                "provider_status": status,
            }

        params = {
            "client_id": self.client_id,
            "response_type": "code",
            "redirect_uri": redirect,
            "response_mode": "query",
            "scope": self.scope,
            "state": state,
        }
        if tenant_hint:
            params["login_hint"] = tenant_hint
        auth_url = f"{status['authority']}/authorize?{urlencode(params)}"
        return {
            "success": True,
            "auth_url": auth_url,
            "state": state,
            "provider_status": status,
        }

    async def complete_login(
        self,
        *,
        code: str,
        redirect_uri: Optional[str] = None,
        mock_profile: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        redirect = redirect_uri or self.redirect_uri
        if code == "mock-auth-code" and self.mock_mode:
            return self._create_mock_session(mock_profile or {})

        status = self.provider_status()
        if not status["configured"]:
            return {
                "success": False,
                "error": "Azure OIDC is not configured for live login.",
                "provider_status": status,
            }
        if httpx is None:
            return {"success": False, "error": "httpx is required for Azure OIDC token exchange."}

        token_url = f"{status['authority']}/token"
        payload = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect,
            "scope": self.scope,
        }
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                response = await client.post(token_url, data=payload)
            if response.status_code >= 400:
                return {
                    "success": False,
                    "error": f"Azure token exchange failed with status {response.status_code}",
                }
            token_payload = response.json()
            claims = self._decode_jwt_payload(token_payload.get("id_token", ""))
            return self._materialize_session(
                provider="azure-oidc",
                email=claims.get("preferred_username") or claims.get("email") or "",
                display_name=claims.get("name") or claims.get("preferred_username") or "Enterprise User",
                external_user_id=claims.get("oid") or claims.get("sub") or "azure-user",
                external_tenant_id=claims.get("tid") or self.azure_tenant_id or "azure-tenant",
                access_token=token_payload.get("access_token"),
                refresh_token=token_payload.get("refresh_token"),
                id_token=token_payload.get("id_token"),
                claims=claims,
            )
        except Exception as exc:  # pragma: no cover
            return {"success": False, "error": str(exc)}

    def get_session(self, session_token: str) -> Optional[Dict[str, Any]]:
        session = self.store.get_session(session_token)
        if not session:
            return None
        expires_at = session.get("expires_at", "")
        if expires_at and expires_at < self.store.now():
            return None
        return self.store.touch_session(session_token)

    def select_workspace(self, session_token: str, workspace_id: Optional[str]) -> Dict[str, Any]:
        session = self.get_session(session_token)
        if not session:
            return {"success": False, "error": "Session not found or expired."}
        if workspace_id:
            workspaces = self.store.list_workspaces(session["tenant_id"])
            if not any(item["workspace_id"] == workspace_id for item in workspaces):
                return {
                    "success": False,
                    "error": f"Workspace {workspace_id} was not found for this tenant.",
                }
        updated = self.store.update_session_scope(session_token, workspace_id)
        return {"success": True, "session": updated}

    def _create_mock_session(self, mock_profile: Dict[str, str]) -> Dict[str, Any]:
        return self._materialize_session(
            provider="azure-oidc-mock",
            email=mock_profile.get("email", "enterprise.user@example.com"),
            display_name=mock_profile.get("display_name", "Enterprise User"),
            external_user_id=mock_profile.get("user_id", "mock-user"),
            external_tenant_id=mock_profile.get("azure_tenant_id", "mock-azure-tenant"),
            claims={
                "mock": True,
                "preferred_username": mock_profile.get("email", "enterprise.user@example.com"),
                "name": mock_profile.get("display_name", "Enterprise User"),
                "tid": mock_profile.get("azure_tenant_id", "mock-azure-tenant"),
                "tenant_name": mock_profile.get("tenant_name", "Enterprise Tenant"),
            },
        )

    def _materialize_session(
        self,
        *,
        provider: str,
        email: str,
        display_name: str,
        external_user_id: str,
        external_tenant_id: str,
        claims: Dict[str, Any],
        access_token: Optional[str] = None,
        refresh_token: Optional[str] = None,
        id_token: Optional[str] = None,
    ) -> Dict[str, Any]:
        tenant_name = claims.get("tenant_name") or claims.get("organization") or "Enterprise Tenant"
        tenant = self.store.upsert_tenant(
            tenant_id=f"tenant-{self.store.slugify(external_tenant_id)}",
            name=tenant_name,
            slug=self.store.slugify(tenant_name),
            azure_tenant_id=external_tenant_id,
            settings={"identity_provider": provider},
        )
        workspaces = self.store.list_workspaces(tenant["tenant_id"])
        workspace = workspaces[0] if workspaces else self.store.ensure_workspace(tenant["tenant_id"])
        user_id = f"user-{self.store.slugify(external_user_id)}"
        existing_membership = self.store.get_membership(
            user_id=user_id,
            tenant_id=tenant["tenant_id"],
            workspace_id=workspace["workspace_id"],
        )
        role = (
            existing_membership["role"]
            if existing_membership
            else ("owner" if self.store.count_memberships_for_tenant(tenant["tenant_id"]) == 0 else "viewer")
        )
        membership = self.store.upsert_membership(
            user_id=user_id,
            tenant_id=tenant["tenant_id"],
            workspace_id=workspace["workspace_id"],
            role=role,
            email=email,
            display_name=display_name,
        )
        expires_at = (
            datetime.now(timezone.utc) + timedelta(hours=8)
        ).isoformat().replace("+00:00", "Z")
        session = self.store.create_session(
            user_id=membership["user_id"],
            email=email,
            display_name=display_name,
            tenant_id=tenant["tenant_id"],
            workspace_id=workspace["workspace_id"],
            role=membership["role"],
            provider=provider,
            expires_at=expires_at,
            claims=claims,
            access_token=access_token,
            refresh_token=refresh_token,
            id_token=id_token,
        )
        self.store.add_audit_event(
            tenant_id=tenant["tenant_id"],
            workspace_id=workspace["workspace_id"],
            user_id=membership["user_id"],
            action="auth.login",
            resource_type="session",
            resource_id=session["session_token"],
            status="success",
            message=f"{display_name} signed in through {provider}.",
            metadata={"email": email, "provider": provider},
        )
        return {
            "success": True,
            "session": session,
            "tenant": tenant,
            "workspace": workspace,
            "membership": membership,
            "provider_status": self.provider_status(),
        }

    def _decode_jwt_payload(self, token: str) -> Dict[str, Any]:
        if not token or token.count(".") < 2:
            return {}
        payload = token.split(".")[1]
        padding = "=" * (-len(payload) % 4)
        try:
            decoded = base64.urlsafe_b64decode((payload + padding).encode("utf-8"))
            return json.loads(decoded.decode("utf-8"))
        except Exception:
            return {}
