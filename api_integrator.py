"""
JARVIS API Integrator — Generic REST/GraphQL client.

Save and reuse API configurations, chain calls with data transformation,
and execute arbitrary HTTP requests with structured results.
"""
import asyncio
import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

try:
    import httpx
    _HTTPX = True
except ImportError:
    httpx = None  # type: ignore
    _HTTPX = False


class APIIntegrator:
    """
    Generic REST / GraphQL client with saved configurations.
    """

    CONFIG_FILE = "memory/api_configs.json"

    def __init__(self, memory_manager=None):
        self.memory = memory_manager
        self.configs: Dict[str, Dict] = {}
        self._load_configs()

    def _load_configs(self) -> None:
        p = Path(self.CONFIG_FILE)
        if p.is_file():
            try:
                self.configs = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                self.configs = {}

    def _save_configs(self) -> None:
        p = Path(self.CONFIG_FILE)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.configs, indent=2), encoding="utf-8")

    # ---- Config management --------------------------------------------------

    def save_api_config(
        self,
        name: str,
        base_url: str,
        headers: Optional[Dict] = None,
        auth_type: str = "none",
        auth_token: str = "",
    ) -> Dict:
        self.configs[name] = {
            "base_url": base_url.rstrip("/"),
            "headers": headers or {},
            "auth_type": auth_type,
            "auth_token": auth_token,
            "created": datetime.now().isoformat(),
        }
        self._save_configs()
        return {"success": True, "name": name}

    def list_configs(self) -> List[str]:
        return list(self.configs.keys())

    # ---- HTTP requests ------------------------------------------------------

    async def request(
        self,
        method: str,
        url: str,
        *,
        config_name: Optional[str] = None,
        headers: Optional[Dict] = None,
        params: Optional[Dict] = None,
        json_body: Optional[Any] = None,
        body: Optional[str] = None,
        timeout: float = 30.0,
    ) -> Dict[str, Any]:
        """Execute an HTTP request."""
        if not _HTTPX:
            return {"success": False, "error": "httpx not installed — pip install httpx"}

        merged_headers = {}
        base = ""

        if config_name and config_name in self.configs:
            cfg = self.configs[config_name]
            base = cfg["base_url"]
            merged_headers.update(cfg.get("headers", {}))
            if cfg.get("auth_type") == "bearer" and cfg.get("auth_token"):
                merged_headers["Authorization"] = f"Bearer {cfg['auth_token']}"
            elif cfg.get("auth_type") == "api_key" and cfg.get("auth_token"):
                merged_headers["X-API-Key"] = cfg["auth_token"]

        if headers:
            merged_headers.update(headers)

        full_url = f"{base}/{url.lstrip('/')}" if base else url

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                r = await client.request(
                    method.upper(),
                    full_url,
                    headers=merged_headers,
                    params=params,
                    json=json_body,
                    content=body,
                )

            # Try to parse JSON response
            try:
                response_data = r.json()
            except Exception:
                response_data = r.text[:5000]

            return {
                "success": 200 <= r.status_code < 400,
                "status_code": r.status_code,
                "data": response_data,
                "headers": dict(r.headers),
            }

        except Exception as e:
            return {"success": False, "error": str(e)}

    # Convenience wrappers
    async def get(self, url: str, **kwargs) -> Dict:
        return await self.request("GET", url, **kwargs)

    async def post(self, url: str, **kwargs) -> Dict:
        return await self.request("POST", url, **kwargs)

    async def put(self, url: str, **kwargs) -> Dict:
        return await self.request("PUT", url, **kwargs)

    async def delete(self, url: str, **kwargs) -> Dict:
        return await self.request("DELETE", url, **kwargs)

    # ---- GraphQL ------------------------------------------------------------

    async def graphql(
        self,
        url: str,
        query: str,
        variables: Optional[Dict] = None,
        **kwargs,
    ) -> Dict:
        """Execute a GraphQL query."""
        body = {"query": query}
        if variables:
            body["variables"] = variables
        return await self.post(url, json_body=body, **kwargs)

    # ---- Chain calls --------------------------------------------------------

    async def chain(
        self,
        steps: List[Dict],
    ) -> Dict[str, Any]:
        """
        Execute a chain of API calls, passing data between steps.

        Each step: {"method": "GET", "url": ..., "extract": "data.items", ...}
        ``extract`` is a dot-separated path to extract from the response
        and pass to the next step via ``{previous}`` placeholder.
        """
        results = []
        previous_data = None

        for i, step in enumerate(steps):
            url = step.get("url", "")
            if previous_data is not None and "{previous}" in url:
                url = url.replace("{previous}", str(previous_data))

            result = await self.request(
                method=step.get("method", "GET"),
                url=url,
                config_name=step.get("config_name"),
                headers=step.get("headers"),
                params=step.get("params"),
                json_body=step.get("json_body"),
            )
            results.append(result)

            if not result.get("success"):
                break

            # Extract data for next step
            extract_path = step.get("extract")
            if extract_path and isinstance(result.get("data"), dict):
                value = result["data"]
                for key in extract_path.split("."):
                    if isinstance(value, dict):
                        value = value.get(key)
                    elif isinstance(value, list) and key.isdigit():
                        value = value[int(key)]
                    else:
                        break
                previous_data = value

        return {
            "success": all(r.get("success") for r in results),
            "steps": len(results),
            "results": results,
        }
