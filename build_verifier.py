"""
Packaging and production verification helpers for the Next.js frontend.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional


class FrontendBuildVerifier:
    """Validate packaging layout and optionally run frontend build checks."""

    def __init__(self, project_root: Optional[str] = None):
        self.project_root = Path(project_root or Path(__file__).resolve().parents[2]).resolve()
        self.ui_root = self.project_root / "ui"

    def resolve_package_file(self) -> Dict[str, Any]:
        candidates = [self.ui_root / "package.json", self.ui_root / "Package.json"]
        existing = [str(path) for path in candidates if path.exists()]
        public_package = self.ui_root / "public" / "package.json"
        warnings: List[str] = []
        canonical = existing[0] if existing else None
        if len(existing) > 1:
            warnings.append("Multiple root package files were found; keep only one canonical package.json.")
        if public_package.exists():
            warnings.append(
                "A stray ui/public/package.json file exists and should not be treated as the app package manifest."
            )
        return {
            "success": bool(canonical),
            "canonical_package": canonical,
            "warnings": warnings,
            "legacy_public_package": str(public_package) if public_package.exists() else None,
        }

    def next_config_status(self) -> Dict[str, Any]:
        canonical = self.ui_root / "next.config.mjs"
        legacy = self.ui_root / "next_config.js"
        return {
            "canonical_next_config": str(canonical) if canonical.exists() else None,
            "legacy_next_config": str(legacy) if legacy.exists() else None,
            "configured": canonical.exists(),
        }

    def environment_report(self) -> Dict[str, Any]:
        required = {
            "NEXT_PUBLIC_API_URL": os.getenv("NEXT_PUBLIC_API_URL"),
            "AZURE_OIDC_CLIENT_ID": os.getenv("AZURE_OIDC_CLIENT_ID"),
            "AZURE_OIDC_TENANT_ID": os.getenv("AZURE_OIDC_TENANT_ID"),
            "AZURE_OIDC_REDIRECT_URI": os.getenv("AZURE_OIDC_REDIRECT_URI"),
            "ALPHA_VANTAGE_API_KEY": os.getenv("ALPHA_VANTAGE_API_KEY"),
        }
        return {
            "configured": {key: bool(value) for key, value in required.items()},
            "missing_keys": [key for key, value in required.items() if not value],
        }

    def packaging_report(self) -> Dict[str, Any]:
        package_state = self.resolve_package_file()
        next_state = self.next_config_status()
        scripts: Dict[str, Any] = {}
        if package_state["canonical_package"]:
            package_payload = json.loads(Path(package_state["canonical_package"]).read_text(encoding="utf-8"))
            scripts = package_payload.get("scripts", {})
        return {
            "success": bool(package_state["canonical_package"] and next_state["configured"]),
            "package": package_state,
            "next_config": next_state,
            "scripts": scripts,
            "environment": self.environment_report(),
        }

    def build_frontend(self) -> Dict[str, Any]:
        report = self.packaging_report()
        npm_executable = shutil.which("npm") or shutil.which("npm.cmd")
        if not report["package"]["canonical_package"]:
            return {"success": False, "error": "No canonical UI package.json file was found.", "report": report}
        if not npm_executable:
            return {"success": False, "error": "npm is not installed or not on PATH.", "report": report}
        if not (self.ui_root / "node_modules").exists():
            return {
                "success": False,
                "error": "ui/node_modules is missing. Install frontend dependencies before build verification.",
                "report": report,
            }
        try:
            result = subprocess.run(
                [npm_executable, "run", "build"],
                cwd=str(self.ui_root),
                capture_output=True,
                text=True,
                check=False,
                timeout=300,
            )
            return {
                "success": result.returncode == 0,
                "stdout": result.stdout[-4000:],
                "stderr": result.stderr[-4000:],
                "report": report,
            }
        except Exception as exc:
            return {"success": False, "error": str(exc), "report": report}

    def smoke_test(self) -> Dict[str, Any]:
        build_dir = self.ui_root / ".next"
        return {
            "success": build_dir.exists(),
            "build_directory": str(build_dir),
            "note": "Smoke test currently verifies that a production build artifact exists.",
        }
